import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const releases = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/releases' }),
  schema: z.object({
    version: z.string(),
    order: z.number(),
    title: z.string(),
    date: z.string(),
    commit: z.string(),
    highestAddr: z.string(),
    binBytes: z.number(),
    dskBytes: z.number(),
    cdtBytes: z.number(),
    freeRamKb: z.number(),
    testsCount: z.number(),
    techStack: z.array(z.string()),
    highlights: z.array(z.string()),
    releaseUrl: z.string(),
  }),
});

export const collections = { releases };
