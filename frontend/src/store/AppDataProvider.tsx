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
  selectedDatasetId: string | null;
  selectDataset: (datasetId: string | null) => void;
  refreshDatasets: () => Promise<DatasetSummary[]>;
};

const STORAGE_KEY = 'real-estate-rag-selected-dataset';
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
  const [selectedDatasetId, setSelectedDatasetId] = useState<string | null>(null);

  const refreshDatasets = useCallback(async () => {
    setDatasetsLoading(true);
    setDatasetsError(null);
    try {
      const result = await listAllDatasets();
      setDatasets(result);
      setDatasetsLoaded(true);
      setSelectedDatasetId((current) => {
        let saved: string | null = null;
        try {
          saved = window.localStorage.getItem(STORAGE_KEY);
        } catch (error) {
          console.error('Unable to read the selected dataset.', error);
        }
        const candidate = current ?? saved;
        if (
          candidate &&
          result.some(
            (item) => item.dataset_id === candidate && hasIndexedRecords(item),
          )
        ) {
          return candidate;
        }
        return result.find(hasIndexedRecords)?.dataset_id ?? null;
      });
      return result;
    } catch (error) {
      const message = getApiErrorMessage(error);
      setDatasetsError(message);
      throw error;
    } finally {
      setDatasetsLoading(false);
    }
  }, []);

  const selectDataset = useCallback((datasetId: string | null) => {
    setSelectedDatasetId(datasetId);
  }, []);

  useEffect(() => {
    void refreshDatasets().catch((error: unknown) => {
      console.error('Unable to load datasets.', error);
    });
  }, [refreshDatasets]);

  useEffect(() => {
    if (!datasetsLoaded) return;
    try {
      if (selectedDatasetId) {
        window.localStorage.setItem(STORAGE_KEY, selectedDatasetId);
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch (error) {
      console.error('Unable to save the selected dataset.', error);
    }
  }, [datasetsLoaded, selectedDatasetId]);

  const value = useMemo(
    () => ({
      datasets,
      searchableDatasets: datasets.filter(hasIndexedRecords),
      datasetsLoading,
      datasetsLoaded,
      datasetsError,
      selectedDatasetId,
      selectDataset,
      refreshDatasets,
    }),
    [
      datasets,
      datasetsLoading,
      datasetsLoaded,
      datasetsError,
      selectedDatasetId,
      selectDataset,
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
