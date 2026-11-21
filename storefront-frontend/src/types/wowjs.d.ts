// wowjs ships no types; only the constructor the storefront uses is declared.
declare module 'wowjs' {
  export class WOW {
    constructor(options?: {
      boxClass?: string;
      animateClass?: string;
      offset?: number;
      mobile?: boolean;
      live?: boolean;
      once?: boolean;
      callback?: (box: HTMLElement) => void;
    });
    init(): void;
  }
}
