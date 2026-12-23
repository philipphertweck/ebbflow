import type { components } from '~/types/api'

type Schemas = components['schemas']

export function useApi() {
  return {
    setup: (body: Schemas['NewPassword']) => $fetch('/api/auth/setup', { method: 'POST', body }),
    login: (body: Schemas['Login']) => $fetch('/api/auth/login', { method: 'POST', body }),
    logout: () => $fetch('/api/auth/logout', { method: 'POST', body: {} }),
    changePassword: (body: Schemas['PasswordChange']) => $fetch('/api/auth/password', { method: 'POST', body }),
    connections: () => $fetch<Schemas['ConnectionOut'][]>('/api/connections'),
    createConnection: (body: Schemas['ConnectionCreate']) =>
      $fetch<Schemas['ConnectionOut']>('/api/connections', { method: 'POST', body }),
    startSync: (connectionId: number, body: Schemas['SyncStart']) =>
      $fetch<Schemas['SyncStarted']>(`/api/connections/${connectionId}/sync`, { method: 'POST', body }),
    deleteConnection: (id: number) =>
      $fetch(`/api/connections/${id}`, { method: 'DELETE', body: {} }), // body makes it application/json
    previewImport: (body: Schemas['ImportPreviewIn']) =>
      $fetch<Schemas['ImportPreviewOut']>('/api/imports/preview', { method: 'POST', body }),
    importCsv: (body: Schemas['ImportIn']) => $fetch<Schemas['ImportOut']>('/api/imports', { method: 'POST', body }),
    syncRun: (runId: number) => $fetch<Schemas['SyncRunOut']>(`/api/sync-runs/${runId}`),
    answer: (runId: number, body: Schemas['AnswerIn']) =>
      $fetch(`/api/sync-runs/${runId}/answer`, { method: 'POST', body }),
    patchAccount: (id: number, body: Schemas['AccountPatch']) =>
      $fetch<Schemas['AccountOut']>(`/api/accounts/${id}`, { method: 'PATCH', body }),
    createCategory: (body: Schemas['CategoryCreate']) =>
      $fetch<Schemas['CategoryOut']>('/api/categories', { method: 'POST', body }),
    patchCategory: (id: number, body: Schemas['CategoryPatch']) =>
      $fetch<Schemas['CategoryOut']>(`/api/categories/${id}`, { method: 'PATCH', body }),
    deleteCategory: (id: number) =>
      $fetch(`/api/categories/${id}`, { method: 'DELETE', body: {} }),
    createCategoryRule: (body: Schemas['CategoryRuleCreate']) =>
      $fetch<Schemas['CategoryRuleOut']>('/api/category-rules', { method: 'POST', body }),
    deleteCategoryRule: (id: number) =>
      $fetch(`/api/category-rules/${id}`, { method: 'DELETE', body: {} }),
    putBudget: (categoryId: number, body: Schemas['BudgetIn']) =>
      $fetch<Schemas['BudgetOut']>(`/api/budgets/${categoryId}`, { method: 'PUT', body }),
    deleteBudget: (categoryId: number) =>
      $fetch(`/api/budgets/${categoryId}`, { method: 'DELETE', body: {} }),
    createGoal: (body: Schemas['GoalIn']) => $fetch<Schemas['GoalOut']>('/api/goals', { method: 'POST', body }),
    putGoal: (id: number, body: Schemas['GoalIn']) =>
      $fetch<Schemas['GoalOut']>(`/api/goals/${id}`, { method: 'PUT', body }),
    deleteGoal: (id: number) => $fetch(`/api/goals/${id}`, { method: 'DELETE', body: {} }),
    setRecurringDismissal: (body: Schemas['RecurringDismissalIn']) =>
      $fetch('/api/recurring/dismissal', { method: 'PUT', body }),
    setTransactionCategory: (id: number, body: Schemas['TransactionCategoryIn']) =>
      $fetch<Schemas['TransactionCategoryOut']>(`/api/transactions/${id}/category`, { method: 'PUT', body }),
    patchTransaction: (id: number, body: Schemas['TransactionPatch']) =>
      $fetch<Schemas['TransactionOut']>(`/api/transactions/${id}`, { method: 'PATCH', body }),
    setSplits: (id: number, body: Schemas['SplitsIn']) =>
      $fetch<Schemas['TransactionOut']>(`/api/transactions/${id}/splits`, { method: 'PUT', body })
  }
}
