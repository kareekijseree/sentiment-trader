import { createContext, useContext, useState, useEffect, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { systemApi } from '../api/client';

interface SymbolConfig {
  name: string;
  type: string;
  active: boolean;
  exchange: string;
  [key: string]: unknown;
}

interface SymbolContextType {
  symbol: string;
  setSymbol: (s: string) => void;
  symbols: Record<string, SymbolConfig>;
  activeSymbols: string[];
  isLoading: boolean;
}

const SymbolContext = createContext<SymbolContextType>({
  symbol: 'BTCUSD',
  setSymbol: () => {},
  symbols: {},
  activeSymbols: [],
  isLoading: true,
});

export function SymbolProvider({ children }: { children: ReactNode }) {
  const [symbol, setSymbolState] = useState<string>(() => {
    return localStorage.getItem('cortex-symbol') || 'BTCUSD';
  });

  const { data: symbols, isLoading } = useQuery<Record<string, SymbolConfig>>({
    queryKey: ['symbols'],
    queryFn: () => systemApi.symbols(),
    refetchInterval: 60_000,
  });

  const activeSymbols = symbols
    ? Object.entries(symbols).filter(([_, cfg]) => cfg.active).map(([s]) => s)
    : [];

  const setSymbol = (s: string) => {
    setSymbolState(s);
    localStorage.setItem('cortex-symbol', s);
  };

  // If current symbol is not in active list, switch to first active
  useEffect(() => {
    if (activeSymbols.length > 0 && !activeSymbols.includes(symbol)) {
      setSymbol(activeSymbols[0]);
    }
  }, [activeSymbols, symbol]);

  return (
    <SymbolContext.Provider value={{ symbol, setSymbol, symbols: symbols || {}, activeSymbols, isLoading }}>
      {children}
    </SymbolContext.Provider>
  );
}

export function useSymbol() {
  return useContext(SymbolContext);
}
