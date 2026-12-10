'use client';

import { useRef, useState } from 'react';
import { uploadDataset } from '../../services/api/ingestion';
import { getApiErrorMessage } from '../../services/api/client';
import { useAppData } from '../../store/AppDataProvider';
import IngestionStatus from './IngestionStatus.jsx';

export default function FileUpload() {
  const fileInput = useRef(null);
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [refreshError, setRefreshError] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const uploadInFlight = useRef(false);
  const { refreshDatasets, selectDataset } = useAppData();

  async function handleSubmit(event) {
    event.preventDefault();
    if (uploadInFlight.current) return;
    setError('');
    setRefreshError('');
    setResult(null);

    if (!file) {
      setError('Choose a CSV file to upload.');
      return;
    }
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setError('Only CSV files are supported.');
      return;
    }
    if (file.size === 0) {
      setError('The selected CSV file is empty.');
      return;
    }

    uploadInFlight.current = true;
    setIsUploading(true);
    try {
      const response = await uploadDataset(file);
      setResult(response);
      try {
        await refreshDatasets();
        if (
          response.valid_records > 0 &&
          response.ingestion_status !== 'rejected'
        ) {
          selectDataset(response.dataset_id);
        }
      } catch {
        setRefreshError(
          'The upload response was received, but the dataset list could not be refreshed.',
        );
      }
      if (response.ingestion_status !== 'rejected') {
        setFile(null);
        if (fileInput.current) fileInput.current.value = '';
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      uploadInFlight.current = false;
      setIsUploading(false);
    }
  }

  return (
    <section className="panel">
      <h3>Upload a property CSV</h3>
      <p className="muted">
        Upload a CSV dataset to validate and index its property records.
      </p>
      <form className="upload-row" onSubmit={handleSubmit}>
        <label className="file-picker">
          <span className="visually-hidden">Choose a CSV file</span>
          <input
            accept=".csv,text/csv"
            disabled={isUploading}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setResult(null);
              setError('');
              setRefreshError('');
            }}
            ref={fileInput}
            type="file"
          />
        </label>
        <button disabled={isUploading || !file} type="submit">
          {isUploading ? 'Uploading…' : 'Upload CSV'}
        </button>
      </form>
      {file && <p className="muted selected-file">{file.name}</p>}
      {error && <p className="api-error" role="alert">{error}</p>}
      <IngestionStatus
        refreshError={refreshError}
        result={result}
        selectedFile={file}
        uploading={isUploading}
      />
    </section>
  );
}
