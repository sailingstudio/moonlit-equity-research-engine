import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router-dom'
import { MoonlitApp } from './standalone/MoonlitApp'
import './standalone/moonlit-standalone.css'
import './standalone/moonlit-editorial.css'
import './standalone/moonlit-chromatic.css'
import './standalone/moonlit-instruments.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      gcTime: 30 * 60_000,
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
      retry: 1,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <HashRouter>
        <MoonlitApp />
      </HashRouter>
    </QueryClientProvider>
  </StrictMode>,
)
