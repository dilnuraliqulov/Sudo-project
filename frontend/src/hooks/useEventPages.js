import { useCallback, useState } from 'react'
import { request } from '../api/client.js'
import { eventListPath, mergeEventPages } from '../data/events.js'
import useResource from './useResource.js'
const idle = { path: '', items: [], loading: false, error: null }
// First page via useResource (refetched when the filters change); "Load more" appends the next ones.
export default function useEventPages(query, category) {
  const firstPath = eventListPath(query, category, 0)
  const first = useResource(firstPath)
  const [more, setMore] = useState(idle)
  const extra = more.path === firstPath ? more : idle
  const items = first.data ? mergeEventPages(first.data.items, extra.items) : []
  const total = first.data?.total ?? 0
  const loadMore = useCallback(async () => {
    setMore({ ...extra, path: firstPath, loading: true, error: null })
    // A page for filters the user has since changed is dropped: `path` no longer matches.
    const keep = (update) => setMore((current) => current.path === firstPath ? update(current) : current)
    try {
      const page = await request(eventListPath(query, category, items.length))
      keep((current) => ({ ...current, items: mergeEventPages(current.items, page.items), loading: false }))
    } catch (error) {
      keep((current) => ({ ...current, loading: false, error }))
    }
  }, [extra, firstPath, query, category, items.length])
  const reload = useCallback(() => { setMore(idle); first.reload() }, [first])
  return { items, total, loading: first.loading, error: first.error, reload, loadMore, loadingMore: extra.loading, moreError: extra.error }
}
