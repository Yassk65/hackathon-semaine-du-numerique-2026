import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { Racine } from './Racine'
import { installerIntercepteur } from './session'

installerIntercepteur()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Racine />
  </StrictMode>,
)
