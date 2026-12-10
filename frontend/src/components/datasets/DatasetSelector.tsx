'use client';

import { useAppData } from '../../store/AppDataProvider';

type DatasetSelectorProps = {
  label?: string;
  disabled?: boolean;
};

export default function DatasetSelector({
  label = 'Dataset',
  disabled = false,
}: DatasetSelectorProps) {
  const {
    searchableDatasets,
    datasetsLoading,
    selectedDatasetId,
    selectDataset,
  } = useAppData();

  return (
    <label className="dataset-selector">
      <span>{label}</span>
      <select
        aria-label={label}
        disabled={
          disabled || datasetsLoading || searchableDatasets.length === 0
        }
        onChange={(event) => selectDataset(event.target.value || null)}
        value={selectedDatasetId ?? ''}
      >
        <option value="">
          {datasetsLoading ? 'Loading datasets…' : 'Select a dataset'}
        </option>
        {searchableDatasets.map((dataset) => (
          <option key={dataset.dataset_id} value={dataset.dataset_id}>
            {dataset.filename} ({dataset.valid_records} records)
          </option>
        ))}
      </select>
    </label>
  );
}
