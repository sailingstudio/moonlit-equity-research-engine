import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Database, CheckCircle2 } from 'lucide-react'
import { clearResearchRequests } from '../research-session'
import { moonlitApi } from '../moonlit-api'

/** The first research action may also authorize the local Workbench session. */
export function SourceAccess({request,onAuthorized}:{request?:string;onAuthorized?:()=>void}={}){
 const qc=useQueryClient()
 const config=useQuery({queryKey:['moonlit-preview-config'],queryFn:moonlitApi.previewConfig,retry:false,staleTime:60_000})
 const [ack,setAck]=useState(false)
 const enable=useMutation({mutationFn:({token}:{token:string;route:string})=>moonlitApi.authorizeProvider(token),onSuccess:(data,input)=>{clearResearchRequests();qc.setQueryData(['moonlit-preview-config'],data);setAck(false);if(data.provider_reads_enabled&&window.location.hash===input.route)onAuthorized?.()},onError:()=>{setAck(false);void config.refetch()}})
 const live=config.isSuccess&&config.data?.provider_reads_enabled===true
 if(config.isPending)return <p className="moonlit-offline-note" role="status">Checking local data-source settings. Fictional examples remain available.</p>
 if(config.isError)return <p className="moonlit-offline-note" role="status"><b>Source configuration unavailable.</b> Real-market research is blocked until local settings can be confirmed. <button className="wb-action" disabled={config.isFetching} type="button" onClick={()=>config.refetch()}>{config.isFetching?'Checking…':'Check settings again'}</button> <Link to="/method?section=quickstart">Open setup and verification instructions.</Link></p>
 if(live)return <div className="moonlit-source-access source-active" role="status"><CheckCircle2 size={17} aria-hidden="true"/><div><strong>Yahoo Finance · enabled</strong><small>{config.data?.provider_authorization_source==='workbench'?'Authorized for this running Workbench. Restart the server to end access.':'Authorized by local environment settings.'} Data is requested only when you choose research or refresh.</small></div></div>
 const token=config.data?.provider_authorization_token
 if(!request)return <p className="moonlit-offline-note"><b>Yahoo Finance · default source.</b> Offline preview · no market data requests. Confirm applicable data rights on your first research request. <Link to="/method?section=quickstart">Open setup and verification instructions.</Link></p>
 return <section className="moonlit-source-access" aria-label="First research authorization"><div className="source-access-heading"><Database size={19} aria-hidden="true"/><div><strong>Yahoo Finance <span>Default source</span></strong><small>Research <b>{request}</b> via Yahoo Finance. No market data requested yet.</small></div></div>
  <div className="source-access-controls"><label><input type="checkbox" checked={ack} onChange={event=>setAck(event.target.checked)} disabled={enable.isPending||!token}/> <span>I have the applicable rights to use this data for my intended purpose.</span></label>
   <button type="button" className="wb-action source-access-enable" disabled={!ack||!token||enable.isPending||config.isFetching} onClick={()=>{if(ack&&token)enable.mutate({token,route:window.location.hash})}}>{enable.isPending?'Authorizing…':'Authorize and research '+request}</button></div>
  <p>This authorizes the requested research and source access until the local server restarts. <Link to="/method?section=quickstart">Open setup and verification instructions.</Link></p>
  {!token&&<p role="status">Session authorization is unavailable here. Check local source settings.</p>}
  {enable.error&&<p className="wb-error-text" role="alert">Could not enable source access: {enable.error.message}</p>}
 </section>
}
