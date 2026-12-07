import test from 'node:test'
import assert from 'node:assert/strict'
import { eventPayload, formatTime, toTashkentInput, categoryInfo, discoveryParams, eventListPath, mergeEventPages, PAGE_SIZE, calendarUrl } from '../src/data/events.js'
const future = '2099-12-31T23:30'
const fields = { title: ' Workshop ', description: ' Details ', location: ' Hall ', category: 'academic', starts_at: future, capacity: '' }
test('Tashkent input converts to UTC independently of device timezone', () => {
  const payload = eventPayload(fields)
  assert.equal(payload.starts_at, '2099-12-31T18:30:00.000Z')
  assert.equal(toTashkentInput(payload.starts_at), future)
  assert.equal(payload.capacity, null)
  assert.equal(payload.title, 'Workshop')
})
test('date formatting crosses the year boundary in Tashkent', () => {
  const output = formatTime('2099-12-31T22:00:00Z')
  assert.match(output, /2100/)
  assert.match(output, /3:00 AM/)
})
test('rejects blank fields, invalid dates and past dates', () => {
  assert.throws(() => eventPayload({ ...fields, title: '  ' }), /cannot be blank/)
  assert.throws(() => eventPayload({ ...fields, starts_at: 'bad' }), /future date/)
  assert.throws(() => eventPayload({ ...fields, starts_at: '2000-01-01T00:00' }), /future date/)
})
test('capacity is a positive whole number or unlimited', () => {
  assert.equal(eventPayload({ ...fields, capacity: '30' }).capacity, 30)
  for (const capacity of ['0','-1','1.5','bad']) assert.throws(() => eventPayload({ ...fields, capacity }), /positive whole number/)
})
test('unknown categories have a safe artwork fallback', () => {
  assert.equal(categoryInfo('unknown').value, 'other')
})

test('live search preserves spaces so a multiword title can be typed', () => {
  let query = ''
  for (const character of 'Campus Culture') {
    query = discoveryParams(query + character, '').get('q') || ''
  }
  assert.equal(query, 'Campus Culture')
  assert.equal(discoveryParams('Campus ', 'cultural').get('q'), 'Campus ')
})

test('event list path sends trimmed search, category and page to the server', () => {
  assert.equal(PAGE_SIZE, 20)
  assert.equal(eventListPath('', '', 0), '/events?limit=20&offset=0')
  assert.equal(eventListPath(' campus culture ', 'cultural', 40), '/events?q=campus+culture&category=cultural&limit=20&offset=40')
  assert.equal(eventListPath('   ', '', 20), '/events?limit=20&offset=20')
  assert.equal(eventListPath('Встреча', '', 0), '/events?q=%D0%92%D1%81%D1%82%D1%80%D0%B5%D1%87%D0%B0&limit=20&offset=0')
})

test('loading more appends the next page without duplicating events', () => {
  const first = [{ id: 1 }, { id: 2 }]
  // An event published while paging shifts the list, so the next page may repeat one.
  assert.deepEqual(mergeEventPages(first, [{ id: 2 }, { id: 3 }]).map((event) => event.id), [1, 2, 3])
  assert.deepEqual(mergeEventPages([], [{ id: 5 }]).map((event) => event.id), [5])
})

test('calendar download link points at the event .ics endpoint', () => {
  assert.equal(calendarUrl(42), '/api/events/42/calendar.ics')
  assert.equal(calendarUrl('7'), '/api/events/7/calendar.ics')
})
