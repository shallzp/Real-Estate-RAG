'use client';

import { useState } from 'react';
import { getApiErrorMessage } from '../../services/api/client';
import { deleteDataset, getDataset } from '../../services/api/datasets';
import { useAppData } from '../../store/AppDataProvider';

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Not available' : date.toLocaleString();
}

function formatStatus(status) {
  return status.replaceAll('_', ' ');
}

export default function DatasetTable() {
  const {
    datasets,
    datasetsLoading,
    datasetsLoaded,
    datasetsError,
    refreshDatasets,
    selectedDatasetId,
    selectDataset,
  } = useAppData();
  const [details, setDetails] = useState({});
  const [openDatasetId, setOpenDatasetId] = useState(null);
  const [loadingDetailsId, setLoadingDetailsId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [actionError, setActionError] = useState('');
  const [actionNotice, setActionNotice] = useState('');

  async function showDetails(datasetId) {
    setActionError('');
    setActionNotice('');
    if (openDatasetId === datasetId) {
      setOpenDatasetId(null);
      return;
    }
    setOpenDatasetId(datasetId);
    if (details[datasetId]) return;

    setLoadingDetailsId(datasetId);
    try {
      const result = await getDataset(datasetId);
      setDetails((current) => ({ ...current, [datasetId]: result }));
    } catch (error) {
      setActionError(getApiErrorMessage(error));
    } finally {
      setLoadingDetailsId(null);
    }
  }

  async function handleDelete(dataset) {
    const confirmed = window.confirm(
      `Delete "${dataset.filename}" and its indexed property records? This cannot be undone.`,
    );
    if (!confirmed) return;

    setActionError('');
    setActionNotice('');
    setDeletingId(dataset.dataset_id);
    try {
      const result = await deleteDataset(dataset.dataset_id);
      if (!result.deleted) {
        throw new Error('The backend did not confirm dataset deletion.');
      }
      setDetails((current) => {
        const next = { ...current };
        delete next[dataset.dataset_id];
        return next;
      });
      setOpenDatasetId(null);
      setActionNotice(
        `Deleted ${dataset.filename} and ${result.vector_records_deleted} indexed records.`,
      );
      try {
        await refreshDatasets();
      } catch {
        setActionError(
          'Deletion succeeded, but the dataset list could not be refreshed.',
        );
      }
    } catch (error) {
      setActionError(getApiErrorMessage(error));
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="dataset-section">
      <div className="section-title-row">
        <div>
          <h3>Datasets</h3>
          <p className="muted">Uploaded files and their indexing status.</p>
        </div>
        <button
          className="secondary-button"
          disabled={datasetsLoading}
          onClick={() => {
            setActionError('');
            void refreshDatasets().catch((error) => {
              setActionError(getApiErrorMessage(error));
            });
          }}
          type="button"
        >
          {datasetsLoading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {datasetsError && (
        <p className="api-error" role="alert">{datasetsError}</p>
      )}
      {actionError && <p className="api-error" role="alert">{actionError}</p>}
      {actionNotice && <p className="api-success" role="status">{actionNotice}</p>}

      {!datasetsLoaded && datasetsLoading ? (
        <p className="muted">Loading datasets…</p>
      ) : datasets.length === 0 ? (
        <div className="empty-state">
          <h4>No datasets yet</h4>
          <p>Upload a CSV file to create the first searchable dataset.</p>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="dataset-table">
            <thead>
              <tr>
                <th scope="col">File</th>
                <th scope="col">Status</th>
                <th scope="col">Indexed</th>
                <th scope="col">Uploaded</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {datasets.map((dataset) => (
                <tr key={dataset.dataset_id}>
                  <td>
                    <strong>{dataset.filename}</strong>
                    <small className="table-subtext">
                      {dataset.dataset_id}
                    </small>
                  </td>
                  <td>
                    <span className={`status-badge status-${dataset.ingestion_status}`}>
                      {formatStatus(dataset.ingestion_status)}
                    </span>
                    <small className="table-subtext">
                      {dataset.valid_records} accepted / {dataset.total_records} rows
                    </small>
                  </td>
                  <td>{dataset.vector_records}</td>
                  <td>{formatDate(dataset.created_at)}</td>
                  <td>
                    <div className="table-actions">
                      <button
                        className="text-button"
                        disabled={loadingDetailsId === dataset.dataset_id}
                        onClick={() => void showDetails(dataset.dataset_id)}
                        type="button"
                      >
                        {loadingDetailsId === dataset.dataset_id
                          ? 'Loading…'
                          : openDatasetId === dataset.dataset_id
                            ? 'Hide details'
                            : 'Details'}
                      </button>
                      <button
                        className="text-button"
                        disabled={
                          dataset.ingestion_status === 'rejected' ||
                          dataset.vector_records === 0
                        }
                        onClick={() => selectDataset(dataset.dataset_id)}
                        type="button"
                      >
                        {selectedDatasetId === dataset.dataset_id
                          ? 'Selected'
                          : dataset.ingestion_status === 'rejected' ||
                              dataset.vector_records === 0
                            ? 'No indexed records'
                            : 'Select'}
                      </button>
                      <button
                        className="text-button danger-text"
                        disabled={deletingId === dataset.dataset_id}
                        onClick={() => void handleDelete(dataset)}
                        type="button"
                      >
                        {deletingId === dataset.dataset_id
                          ? 'Deleting…'
                          : 'Delete'}
                      </button>
                    </div>
                    {openDatasetId === dataset.dataset_id && (
                      <div className="dataset-details">
                        {details[dataset.dataset_id] ? (
                          <>
                            <span>
                              Rejected: {details[dataset.dataset_id].invalid_records}
                            </span>
                            <span>
                              Duplicates: {details[dataset.dataset_id].duplicate_records}
                            </span>
                            <span>
                              Vector records: {details[dataset.dataset_id].vector_records}
                            </span>
                          </>
                        ) : (
                          <span className="muted">Loading dataset details…</span>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
