/** size.co.uk's slider chevron (10×16), pointing left or right. */
export const SliderChevron = ({ direction }: { direction: 'left' | 'right' }) => (
  <svg width="10" height="16" viewBox="0 0 10 16" fill="currentColor" aria-hidden="true" focusable="false">
    {direction === 'left' ? (
      <path d="M.647 8.353a.5.5 0 0 1 0-.706l6-6a.5.5 0 0 1 .707.707L1.707 8l5.647 5.647a.5.5 0 0 1-.707.707l-6-6Z" />
    ) : (
      <path d="M9.354 7.647a.5.5 0 0 1 0 .706l-6 6a.5.5 0 0 1-.707-.707L8.293 8 2.647 2.353a.5.5 0 0 1 .707-.707l6 6Z" />
    )}
  </svg>
);

/** The card wishlist heart (16px, outlined; filled when saved via CSS). */
export const CardHeart = () => (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.1" aria-hidden="true" focusable="false">
    <path d="M8 14.2 2 8.8A3.9 3.9 0 0 1 .8 6V5.8a3.7 3.7 0 0 1 6.3-2.6L8 4.1l.9-.9a3.7 3.7 0 0 1 6.3 2.6V6a3.9 3.9 0 0 1-1.2 2.8L8 14.2Z" />
  </svg>
);

/** Quick View's eye (17px, white stroke). */
export const QuickViewEye = () => (
  <svg width="17" height="17" viewBox="0 0 17 17" fill="none" aria-hidden="true" focusable="false">
    <path
      d="M15.167 8.5s-2 4-6.667 4C3.834 12.5 1.834 8.5 1.834 8.5s2-4 6.666-4c4.667 0 6.667 4 6.667 4Z"
      stroke="currentColor"
      strokeWidth="1.2"
      strokeLinecap="round"
    />
    <circle cx="8.5" cy="8.5" r="2" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
  </svg>
);
