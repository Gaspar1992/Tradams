import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const defaultDistDir = new URL('../dist', import.meta.url).pathname;
const sriRegex = /^(sha256|sha384|sha512)-[A-Za-z0-9+/=]+$/;
const externalSrcRegex = /^(https?:)?\/\//i;
const unsafeHrefSchemeRegex = /^(?:javascript|data|vbscript):/i;

function collectHtmlFiles(dir) {
  const results = [];
  for (const entry of readdirSync(dir)) {
    const fullPath = join(dir, entry);
    const stat = statSync(fullPath);
    if (stat.isDirectory()) {
      results.push(...collectHtmlFiles(fullPath));
    } else if (entry.endsWith('.html')) {
      results.push(fullPath);
    }
  }
  return results;
}

function parseAttributes(tag) {
  const attrs = new Map();
  const attrRegex = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
  // Strip opening tag name and closing >
  const body = tag.replace(/^<[a-zA-Z0-9-]+\s*/, '').replace(/\/?>$/, '');
  let match;
  while ((match = attrRegex.exec(body)) !== null) {
    const name = match[1].toLowerCase();
    const value = match[2] ?? match[3] ?? match[4] ?? '';
    attrs.set(name, value);
  }
  return attrs;
}

function decodeHtmlEntities(value) {
  return value
    .replace(/&#x([0-9a-f]+);?/gi, (_, hex) => {
      const codePoint = Number.parseInt(hex, 16);
      return Number.isFinite(codePoint) && codePoint <= 0x10ffff ? String.fromCodePoint(codePoint) : '';
    })
    .replace(/&#([0-9]+);?/g, (_, dec) => {
      const codePoint = Number.parseInt(dec, 10);
      return Number.isFinite(codePoint) && codePoint <= 0x10ffff ? String.fromCodePoint(codePoint) : '';
    })
    .replace(/&colon;/gi, ':')
    .replace(/&tab;/gi, '\t')
    .replace(/&newline;/gi, '\n')
    .replace(/&amp;/gi, '&');
}

export function isUnsafeHref(href) {
  if (typeof href !== 'string') {
    return false;
  }

  const decoded = decodeHtmlEntities(href);
  // Strip ASCII control characters and whitespace before checking the scheme
  // (browsers strip leading/trailing whitespace and embedded ASCII tab/CR/LF).
  const normalized = decoded.replace(/[\u0000-\u001f\u007f]/g, '').trimStart();
  return unsafeHrefSchemeRegex.test(normalized);
}

export function verifyHtmlSecurity(html, relPath = 'index.html') {
  const errors = [];
  let externalScriptCount = 0;
  let jsonLdScriptCount = 0;

  // 1. Check CSP meta tag
  const metaTags = html.match(/<meta\b[^>]*>/gi) ?? [];
  let cspContent = '';
  for (const metaTag of metaTags) {
    const attrs = parseAttributes(metaTag);
    if ((attrs.get('http-equiv') ?? '').toLowerCase() === 'content-security-policy') {
      cspContent = attrs.get('content') ?? '';
      break;
    }
  }

  if (!cspContent.trim()) {
    errors.push(`${relPath}: missing <meta http-equiv="Content-Security-Policy"> tag`);
  } else {
    const directives = new Map(
      cspContent
        .split(';')
        .map((part) => part.trim())
        .filter(Boolean)
        .map((part) => {
          const [name, ...values] = part.split(/\s+/);
          return [name.toLowerCase(), values];
        }),
    );

    if (!directives.get('default-src')?.includes("'self'")) {
      errors.push(`${relPath}: CSP must include default-src 'self'`);
    }
    if (!directives.get('object-src')?.includes("'none'")) {
      errors.push(`${relPath}: CSP must include object-src 'none'`);
    }
    if (!directives.get('base-uri')?.includes("'self'")) {
      errors.push(`${relPath}: CSP must include base-uri 'self'`);
    }
    const scriptSrc = directives.get('script-src') ?? [];
    if (!scriptSrc.includes("'self'")) {
      errors.push(`${relPath}: CSP must include script-src 'self'`);
    }
    if (scriptSrc.includes("'unsafe-inline'")) {
      errors.push(`${relPath}: CSP script-src must not allow 'unsafe-inline'`);
    }
  }

  // 2. Check all <script> tags
  const scriptOpenRegex = /<script\b(?:"[^"]*"|'[^']*'|[^'">])*>/gi;
  const scriptCloseRegex = /<\/script\b[^>]*>/gi;
  let scriptMatch;
  while ((scriptMatch = scriptOpenRegex.exec(html)) !== null) {
    const scriptTag = scriptMatch[0];
    const attrs = parseAttributes(scriptTag);
    const src = attrs.get('src');
    const type = (attrs.get('type') ?? '').toLowerCase();

    if (src) {
      if (externalSrcRegex.test(src)) {
        externalScriptCount += 1;
        const integrity = attrs.get('integrity') ?? '';
        const hasCrossorigin = attrs.has('crossorigin');
        if (!sriRegex.test(integrity)) {
          errors.push(`${relPath}: external script "${src}" is missing a valid SRI integrity attribute`);
        }
        if (!hasCrossorigin) {
          errors.push(`${relPath}: external script "${src}" is missing a crossorigin attribute`);
        }
      }
    } else if (type !== 'application/ld+json') {
      errors.push(`${relPath}: unexpected inline executable <script> tag found (type="${type || 'text/javascript'}")`);
    } else {
      jsonLdScriptCount += 1;
      const bodyStart = scriptMatch.index + scriptTag.length;
      scriptCloseRegex.lastIndex = bodyStart;
      const closeMatch = scriptCloseRegex.exec(html);

      if (!closeMatch) {
        errors.push(`${relPath}: unclosed <script type="application/ld+json"> tag`);
      } else {
        const body = html.slice(bodyStart, closeMatch.index);
        if (body.includes('<')) {
          errors.push(`${relPath}: JSON-LD script block contains raw "<" character`);
        }
        try {
          JSON.parse(body);
        } catch (err) {
          const message = err instanceof Error ? err.message : String(err);
          errors.push(`${relPath}: JSON-LD script block contains invalid JSON (${message})`);
        }
      }
    }
  }

  // 3. Check all <a> tags for unsafe href URI schemes
  const anchorTags = html.match(/<a\b(?:"[^"]*"|'[^']*'|[^'">])*>/gi) ?? [];
  for (const anchorTag of anchorTags) {
    const attrs = parseAttributes(anchorTag);
    if (!attrs.has('href')) {
      continue;
    }
    const href = attrs.get('href') ?? '';
    if (isUnsafeHref(href)) {
      errors.push(`${relPath}: anchor tag uses an unsafe href scheme ("${href}")`);
    }
  }

  return { errors, externalScriptCount, jsonLdScriptCount };
}

export function verifyDistDirectory(distDir = defaultDistDir) {
  const htmlFiles = collectHtmlFiles(distDir);
  if (htmlFiles.length === 0) {
    return {
      ok: false,
      htmlFileCount: 0,
      externalScriptCount: 0,
      jsonLdScriptCount: 0,
      errors: [`No HTML files found in ${distDir}`],
    };
  }

  const indexHtml = join(distDir, 'index.html');
  if (!htmlFiles.includes(indexHtml)) {
    return {
      ok: false,
      htmlFileCount: htmlFiles.length,
      externalScriptCount: 0,
      jsonLdScriptCount: 0,
      errors: [`Expected ${indexHtml} to exist`],
    };
  }

  const errors = [];
  let externalScriptCount = 0;
  let jsonLdScriptCount = 0;

  for (const filePath of htmlFiles) {
    const relPath = relative(distDir, filePath);
    const html = readFileSync(filePath, 'utf8');
    const result = verifyHtmlSecurity(html, relPath);
    errors.push(...result.errors);
    externalScriptCount += result.externalScriptCount;
    jsonLdScriptCount += result.jsonLdScriptCount;
  }

  return {
    ok: errors.length === 0,
    htmlFileCount: htmlFiles.length,
    externalScriptCount,
    jsonLdScriptCount,
    errors,
  };
}

const isMainModule =
  process.argv[1] && resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1]);

if (isMainModule) {
  const result = verifyDistDirectory(defaultDistDir);
  if (!result.ok) {
    console.error('Security verification failed:');
    for (const err of result.errors) {
      console.error(`  - ${err}`);
    }
    process.exit(1);
  }

  console.log(
    `Security verification passed: ${result.htmlFileCount} HTML files checked, ${result.externalScriptCount} external script(s) pinned with SRI + crossorigin, ${result.jsonLdScriptCount} JSON-LD block(s) validated, CSP and anchor href schemes verified.`,
  );
}
