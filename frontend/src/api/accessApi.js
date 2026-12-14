import { apiClient } from './apiClient';

const companyPath = (id) => `/access/companies/${encodeURIComponent(id)}`;

export const accessApi = {
  overview: () => apiClient.get('/access/overview'),
  company: (id) => apiClient.get(companyPath(id)),
  createCompany: (payload) => apiClient.post('/access/companies', payload),
  accounts: (id, offset) => apiClient.get(`${companyPath(id)}/accounts`, { params: { offset } }),
  createAccount: (id, payload) => apiClient.post(`${companyPath(id)}/accounts`, payload),
  setAccountStatus: (id, userId, isActive) => apiClient.patch(
    `${companyPath(id)}/accounts/${encodeURIComponent(userId)}`, { is_active: isActive },
  ),
  vehicles: (id, offset) => apiClient.get(`${companyPath(id)}/vehicles`, { params: { offset } }),
  registerVehicle: (payload) => apiClient.post('/vehicles', payload),
  assignedVehicle: () => apiClient.get('/access/assigned-vehicle'),
};
