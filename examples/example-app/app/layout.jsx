import '@fontsource-variable/dm-sans/index.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@xyflow/react/dist/style.css'
import './style.css'

export const metadata = {
  title: 'Ephemeral Agents · Playground',
  description: 'Run a guided investigation with real workers and revocable permissions.',
}

export default function Layout({ children }) {
  return <html lang="en"><body>{children}</body></html>
}
