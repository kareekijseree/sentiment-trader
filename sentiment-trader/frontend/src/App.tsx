import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { SymbolProvider } from './contexts/SymbolContext';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { Ideas } from './pages/Ideas';
import { IdeaDetail } from './pages/IdeaDetail';
import { Settings } from './pages/Settings';
import { Costs } from './pages/Costs';
import { Memory } from './pages/Memory';
import { Jobs } from './pages/Jobs';
import { Agent } from './pages/Agent';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <SymbolProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Dashboard />} />
              <Route path="/ideas" element={<Ideas />} />
              <Route path="/ideas/:id" element={<IdeaDetail />} />
              <Route path="/memory" element={<Memory />} />
              <Route path="/jobs" element={<Jobs />} />
              <Route path="/costs" element={<Costs />} />
              <Route path="/agent" element={<Agent />} />
              <Route path="/settings" element={<Settings />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </SymbolProvider>
    </QueryClientProvider>
  );
}
