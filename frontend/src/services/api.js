import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
});

export const lineageApi = {
  getAllTables: () => api.get('/tables'),
  
  getFullLineage: () => api.get('/lineage/full'),
  
  getTableLineage: (tableName, depth = 3) => 
    api.get(`/lineage/table/${tableName}`, { params: { depth } }),
  
  getStatistics: () => api.get('/statistics'),
  
  parseSql: (sql, dialect = 'hive') => 
    api.post('/parse/sql', { sql, dialect }),
  
  addLineage: (data) => api.post('/lineage/add', data),
  
  clearAll: () => api.delete('/lineage/clear'),

  getDownstreamImpact: (tableName, depth = 10) =>
    api.get(`/impact/downstream/${tableName}`, { params: { depth } }),

  getUpstreamImpact: (tableName, depth = 10) =>
    api.get(`/impact/upstream/${tableName}`, { params: { depth } }),
};

export default api;
