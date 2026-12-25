export const money = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
})

export const moneyPrecise = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export function percent(value: number | null | undefined, digits = 2) {
  if (value == null || Number.isNaN(value)) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'percent',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value)
}

export function signedMoney(value: number | null | undefined) {
  if (value == null || Number.isNaN(value)) return '—'
  const prefix = value > 0 ? '+' : ''
  return `${prefix}${money.format(value)}`
}

export function tone(value: number | null | undefined) {
  if (value == null || value === 0) return 'neutral'
  return value > 0 ? 'positive' : 'negative'
}
