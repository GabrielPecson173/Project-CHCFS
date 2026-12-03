import dayjs from 'dayjs'

/** ISO datetime to <input type="datetime-local"> value, in browser time. */
export const toInputValue = (iso: string) => dayjs(iso).format('YYYY-MM-DDTHH:mm')

export const toIso = (inputValue: string) => dayjs(inputValue).toISOString()
