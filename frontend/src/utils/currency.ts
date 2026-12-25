/**
 * Format a price with its currency code always visible.
 * e.g. NZD → "NZ$28.77", USD → "US$4.47", GBP → "£12.99"
 *
 * We use `currencyDisplay: "narrowSymbol"` so you get "NZ$" not "$",
 * which avoids ambiguity between AUD/NZD/USD etc.
 */
export function formatPrice(price: number, currency: string): string {
  const code = (currency || 'USD').toUpperCase();
  try {
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: code,
      currencyDisplay: 'narrowSymbol',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(price);
  } catch {
    // Fallback for unrecognised currency codes
    return `${code} ${price.toFixed(2)}`;
  }
}

/**
 * Display an item's price in the user's preferred currency when a
 * converted_price is available, otherwise show the raw scraped price.
 * Always includes the currency code so there's no ambiguity.
 */
export function displayPrice(item: {
  price?: number | null;
  currency: string;
  converted_price?: number | null;
  display_currency?: string | null;
}): string {
  if (item.converted_price != null && item.display_currency) {
    return formatPrice(item.converted_price, item.display_currency);
  }
  if (item.price != null) {
    return formatPrice(item.price, item.currency || 'USD');
  }
  return '';
}
