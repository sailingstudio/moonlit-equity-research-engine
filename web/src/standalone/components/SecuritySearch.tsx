import { useQueryClient } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { FormEvent, useEffect, useRef, useState } from 'react'
import { moonlitApi, type SecuritySearchResult } from '../moonlit-api'

type SecuritySearchProps = {
  initialValue?: string
  variant: 'landing' | 'compact'
  onResolve: (ticker: string) => void
  autoFocus?: boolean
}

export function SecuritySearch({ initialValue = '', variant, onResolve, autoFocus }: SecuritySearchProps) {
  const [value, setValue] = useState(initialValue)
  const [feedback, setFeedback] = useState('')
  const [open, setOpen] = useState(false)
  const [results,setResults]=useState<SecuritySearchResult[]>([])
  const [loading,setLoading]=useState(false)
  const queryClient = useQueryClient()
  const rootRef = useRef<HTMLFormElement>(null)
  const requestSequence=useRef(0)
  const mounted=useRef(false)

  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;requestSequence.current++}},[])
  useEffect(()=>{requestSequence.current++;setValue(initialValue);setResults([]);setLoading(false);setOpen(false)},[initialValue])

  function choose(result: SecuritySearchResult) {
    requestSequence.current++
    setResults([])
    setLoading(false)
    setValue(result.symbol)
    setFeedback('')
    setOpen(false)
    onResolve(result.symbol)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const sequence=++requestSequence.current
    const submittedRoute=window.location.hash
    const isCurrent=()=>mounted.current&&sequence===requestSequence.current&&window.location.hash===submittedRoute
    const normalized = value.trim()
    if (normalized.length < 2 && !/^[a-zA-Z]$/.test(normalized)) {
      setFeedback('Enter a company name or ticker.')
      return
    }
    setFeedback('')
    setResults([])
    setOpen(false)
    setLoading(true)
    try {
      const payload = await queryClient.fetchQuery({
        queryKey: ['moonlit-security-search', normalized.toLowerCase()],
        queryFn: () => moonlitApi.search(normalized),
        staleTime: 10 * 60_000,
        retry:false,
      })
      if(!isCurrent())return // an edit, later submit, selection or unmount superseded this response
      setLoading(false)
      const exact = payload.results.find((result) => result.symbol.toLowerCase() === normalized.toLowerCase() || result.name.toLowerCase() === normalized.toLowerCase())
      if (exact) choose(exact)
      else if (payload.results.length===1) choose(payload.results[0])
      else if (payload.results.length>1) {
        setResults(payload.results)
        setOpen(true)
        setFeedback('Choose the intended security from the matches.')
      } else {
        setOpen(false)
        setFeedback('No US-listed security found. Try a ticker or company name.')
      }
    } catch (error) {
      if(!isCurrent())return
      setOpen(false)
      setLoading(false)
      setFeedback(error instanceof Error ? error.message : 'Search is temporarily unavailable. Try a ticker.')
    }
  }

  const landing = variant === 'landing'
  return <form ref={rootRef} onSubmit={submit} className={landing ? 'moonlit-landing-search' : 'moonlit-ticker-search'} onBlur={(event) => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false)
  }}>
    <div className="moonlit-search-field">
      <label><Search size={landing ? 23 : 17} aria-hidden="true" /><input aria-label="Company or ticker" value={value} onChange={(event) => { requestSequence.current++; setValue(event.target.value); setFeedback(''); setLoading(false); setResults([]);setOpen(false) }} placeholder={landing ? 'Search a company or ticker' : 'Search'} autoFocus={autoFocus} autoComplete="off" /></label>
      {open ? <div className="moonlit-search-menu" role="listbox" aria-label="Security suggestions">
        {results.length ? results.map((result) => <button type="button" role="option" aria-selected="false" key={result.symbol} onMouseDown={(event) => event.preventDefault()} onClick={() => choose(result)}><strong>{result.symbol}</strong><span>{result.name}</span><small>{result.exchange} · {result.quote_type === 'ETF' ? 'ETF' : 'Equity'}</small></button>) : <p>No US-listed matches</p>}
      </div> : null}
    </div>
    <button type="submit" className="moonlit-search-submit" aria-label={landing ? undefined : 'Open research'}>{landing ? 'Research' : <Search size={18} aria-hidden="true" />}</button>
    {loading||feedback ? <p className="moonlit-search-feedback" role="status">{loading?'Finding matches…':feedback}</p> : null}
  </form>
}
