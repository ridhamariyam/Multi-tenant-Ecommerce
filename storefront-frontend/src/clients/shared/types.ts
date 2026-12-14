import type { SizeDemo } from '@/lib/storefront/sizeDemo';

/** A client's refinement: gets the shared Slyd starter for a client's store and returns that store's version. */
export type ClientRefine = (starter: SizeDemo) => SizeDemo;
