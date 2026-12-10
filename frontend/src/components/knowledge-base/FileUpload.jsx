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
  const [isDragging, setIsDragging] = useState(false);
  const uploadInFlight = useRef(false);
  const { refreshDatasets } = useAppData();

  function handleFileSelection(selectedFile) {
    setFile(selectedFile);
    setResult(null);
    setError('');
    setRefreshError('');
  }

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
      <form className="upload-form" onSubmit={handleSubmit}>
        <label
          className={`upload-dropzone${isDragging ? ' is-dragging' : ''}`}
          onDragEnter={(event) => {
            event.preventDefault();
            if (!isUploading) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDragOver={(event) => {
            event.preventDefault();
            if (!isUploading) setIsDragging(true);
          }}
          onDrop={(event) => {
            event.preventDefault();
            setIsDragging(false);
            if (!isUploading) {
              handleFileSelection(event.dataTransfer.files?.[0] ?? null);
            }
          }}
        >
          <input
            accept=".csv,text/csv"
            aria-label="Choose a property CSV file"
            className="visually-hidden"
            disabled={isUploading}
            onChange={(event) => {
              handleFileSelection(event.target.files?.[0] ?? null);
            }}
            ref={fileInput}
            type="file"
          />
          <span className="upload-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <path d="M12 15V3m0 0L7 8m5-5 5 5M5 14v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5" />
            </svg>
          </span>
          <span className="upload-drop-title">Drop a CSV file here</span>
          <span className="upload-drop-description">
            Upload property data to index records and ask questions with citations.
          </span>
          <span className="upload-drop-action">Or click to select</span>
        </label>
        {file && (
          <div className="upload-actions">
            <p className="muted selected-file" title={file.name}>{file.name}</p>
            <button disabled={isUploading} type="submit">
              {isUploading ? 'Uploading…' : 'Upload CSV'}
            </button>
          </div>
        )}
      </form>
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
