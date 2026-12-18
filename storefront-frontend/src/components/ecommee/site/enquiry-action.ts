'use server';

import { apiRequest } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { isMarketingHost } from '@/lib/ecommee-site';
import { shopperHost } from '@/lib/api/visited-host';
import { headers } from 'next/headers';

export type EnquiryState = {
  status: 'idle' | 'sent' | 'error';
  message: string | null;
  fields: Partial<Record<'name' | 'business' | 'phone' | 'sells', string>>;
  values: Partial<Record<'name' | 'business' | 'phone' | 'sells', string>>;
};

const FIELDS = ['name', 'business', 'phone', 'sells'] as const;

/** Send the contact page's enquiry to the team (API: team inbox + email). */
export async function sendEnquiry(_previous: EnquiryState, form: FormData): Promise<EnquiryState> {
  const values = Object.fromEntries(FIELDS.map(f => [f, String(form.get(f) ?? '').trim()])) as EnquiryState['values'];
  if (!isMarketingHost(shopperHost(await headers()))) {
    return { status: 'error', message: 'This form only works on ecommee.online.', fields: {}, values };
  }
  const fields: EnquiryState['fields'] = {};
  if (!values.name) fields.name = 'Enter your name.';
  if (!values.business) fields.business = 'Enter your business name.';
  if (!/^(?:\+?91)?[6-9]\d{9}$/.test((values.phone ?? '').replace(/[\s()-]/g, ''))) fields.phone = 'Enter a 10-digit Indian mobile number.';
  if (!values.sells) fields.sells = 'Tell us what you sell.';
  if (Object.keys(fields).length) return { status: 'error', message: 'Please check the fields marked below.', fields, values };

  try {
    await apiRequest('/site/enquiries', {
      method: 'POST',
      cache: 'no-store',
      body: { ...values, website: String(form.get('website') ?? '') || null },
    });
    return { status: 'sent', message: null, fields: {}, values: {} };
  } catch (error) {
    if (error instanceof ApiError && error.status === 429) {
      return { status: 'error', message: 'Too many messages from this connection. Please message us on WhatsApp instead.', fields: {}, values };
    }
    if (error instanceof ApiError && error.status === 422) {
      const fromApi: EnquiryState['fields'] = {};
      for (const d of error.details) {
        const key = d.field.split('.').pop() as keyof EnquiryState['fields'];
        if (FIELDS.includes(key as (typeof FIELDS)[number])) fromApi[key] = d.message.replace(/^Value error, /, '');
      }
      return { status: 'error', message: 'Please check the fields marked below.', fields: fromApi, values };
    }
    return { status: 'error', message: 'We could not send that just now. Please message us on WhatsApp instead.', fields: {}, values };
  }
}
