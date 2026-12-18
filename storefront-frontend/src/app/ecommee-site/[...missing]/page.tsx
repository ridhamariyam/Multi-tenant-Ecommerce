import { notFound } from 'next/navigation';

/** Any other address on ecommee.online: the website's own 404. */
export default function Missing() {
  notFound();
}
