import { test as setup } from '@playwright/test'
import { logIn, STATE } from './login'

setup('set the password or log in', async ({ request }) => {
  await logIn(request)
  await request.storageState({ path: STATE })
})
