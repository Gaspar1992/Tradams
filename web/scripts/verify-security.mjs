import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const distDir = new URL('../dist', import.meta.url).pathname;
const sriRegex = /^(sha256|sha384|sha512)-[A-Za-z0-9+/=]+$/;
const externalSrcRegex = /^(https?:)?\/\//i;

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

const htmlFiles = collectHtmlFiles(distDir);
if (htmlFiles.length === 0) {
  console.error(`No HTML files found in ${distDir}`);
  process.exit(1);
}

const indexHtml = join(distDir, 'index.html');
if (!htmlFiles.includes(indexHtml)) {
  console.error(`Expected ${indexHtml} to exist`);
  process.exit(1);
}

const errors = [];
let externalScriptCount = 0;

for (const filePath of htmlFiles) {
  const relPath = relative(distDir, filePath);
  const html = readFileSync(filePath, 'utf8');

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
  const scriptTags = html.match(/<script\b[^>]*>/gi) ?? [];
  for (const scriptTag of scriptTags) {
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
    }
  }
}

if (errors.length > 0) {
  console.error('Security verification failed:');
  for (const err of errors) {
    console.error(`  - ${err}`);
  }
  process.exit(1);
}

console.log(
  `Security verification passed: ${htmlFiles.length} HTML files checked, ${externalScriptCount} external script(s) pinned with SRI + crossorigin, CSP verified.`,
);
