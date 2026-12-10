'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { getApiErrorMessage } from '../services/api/client';
import { listAllDatasets } from '../services/api/datasets';
import type { DatasetSummary } from '../services/api/types';

type AppDataContextValue = {
  datasets: DatasetSummary[];
  searchableDatasets: DatasetSummary[];
  datasetsLoading: boolean;
  datasetsLoaded: boolean;
  datasetsError: string | null;
  refreshDatasets: () => Promise<DatasetSummary[]>;
};

const AppDataContext = createContext<AppDataContextValue | null>(null);

function hasIndexedRecords(dataset: DatasetSummary): boolean {
  return dataset.ingestion_status !== 'rejected' && dataset.vector_records > 0;
}

export default function AppDataProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(false);
  const [datasetsLoaded, setDatasetsLoaded] = useState(false);
  const [datasetsError, setDatasetsError] = useState<string | null>(null);

  const refreshDatasets = useCallback(async () => {
    setDatasetsLoading(true);
    setDatasetsError(null);
    try {
      const result = await listAllDatasets();
      setDatasets(result);
      setDatasetsLoaded(true);
      return result;
    } catch (error) {
      const message = getApiErrorMessage(error);
      setDatasetsError(message);
      throw error;
    } finally {
      setDatasetsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshDatasets().catch((error: unknown) => {
      console.error('Unable to load datasets.', error);
    });
  }, [refreshDatasets]);

  const value = useMemo(
    () => ({
      datasets,
      searchableDatasets: datasets.filter(hasIndexedRecords),
      datasetsLoading,
      datasetsLoaded,
      datasetsError,
      refreshDatasets,
    }),
    [
      datasets,
      datasetsLoading,
      datasetsLoaded,
      datasetsError,
      refreshDatasets,
    ],
  );

  return (
    <AppDataContext.Provider value={value}>
      {children}
    </AppDataContext.Provider>
  );
}

export function useAppData(): AppDataContextValue {
  const context = useContext(AppDataContext);
  if (!context) {
    throw new Error('useAppData must be used within AppDataProvider.');
  }
  return context;
}
