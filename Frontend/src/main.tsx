import '@mantine/core/styles.css'
import '@mantine/notifications/styles.css'

import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { RouterProvider } from 'react-router/dom'

import { queryClient } from './lib/queryClient'
import { store } from './lib/store'
import { fetchSession } from './features/auth/authSlice'
import { router } from './routers'
import { theme } from './theme'

const root = document.getElementById('root')
if (!root) throw new Error('Missing #root element')

void store.dispatch(fetchSession())

createRoot(root).render(
  <StrictMode>
    <Provider store={store}>
      <QueryClientProvider client={queryClient}>
        <MantineProvider theme={theme} defaultColorScheme="auto">
          <Notifications />
          <RouterProvider router={router} />
        </MantineProvider>
      </QueryClientProvider>
    </Provider>
  </StrictMode>,
)