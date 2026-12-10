'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import DatasetSelector from '../../components/datasets/DatasetSelector';
import PropertyCard from '../../components/properties/PropertyCard.jsx';
import PropertyFilters from '../../components/properties/PropertyFilters.jsx';
import { getApiErrorMessage } from '../../services/api/client';
import { getProperty, listProperties } from '../../services/api/properties';
import type {
  PropertyFilters as PropertyFilterValues,
  PropertyListResponse,
  PropertyRecord,
} from '../../services/api/types';
import { useAppData } from '../../store/AppDataProvider';

const PAGE_SIZE = 12;

export default function PropertiesPage() {
  const {
    datasetsLoaded,
    selectedDatasetId,
    datasets,
    searchableDatasets,
  } = useAppData();
  const [filters, setFilters] = useState<PropertyFilterValues>({});
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<PropertyListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selectedProperty, setSelectedProperty] = useState<PropertyRecord | null>(
    null,
  );
  const [detailLoading, setDetailLoading] = useState(false);
  const requestId = useRef(0);

  const loadProperties = useCallback(async () => {
    const currentRequestId = ++requestId.current;
    if (!selectedDatasetId) {
      setResult(null);
      setLoading(false);
      setError('');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const response = await listProperties({
        dataset_id: selectedDatasetId,
        page,
        page_size: PAGE_SIZE,
        filters,
      });
      if (currentRequestId === requestId.current) setResult(response);
    } catch (requestError) {
      if (currentRequestId === requestId.current) {
        setError(getApiErrorMessage(requestError));
        setResult(null);
      }
    } finally {
      if (currentRequestId === requestId.current) setLoading(false);
    }
  }, [filters, page, selectedDatasetId]);

  useEffect(() => {
    if (!datasetsLoaded) return;
    void loadProperties();
    return () => {
      requestId.current += 1;
    };
  }, [datasetsLoaded, loadProperties]);

  useEffect(() => {
    setSelectedProperty(null);
  }, [selectedDatasetId]);

  async function openProperty(property: PropertyRecord) {
    if (!selectedDatasetId) return;
    setError('');
    setDetailLoading(true);
    try {
      const record = await getProperty(property.property_id, selectedDatasetId);
      setSelectedProperty(record);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setDetailLoading(false);
    }
  }

  function applyFilters(nextFilters: PropertyFilterValues) {
    setFilters(nextFilters);
    setPage(1);
  }

  const pageCount = result
    ? Math.max(1, Math.ceil(result.total / result.page_size))
    : 1;
  const selectedDataset = datasets.find(
    (dataset) => dataset.dataset_id === selectedDatasetId,
  );

  return (
    <>
      <div className="page-heading">
        <h2>Properties</h2>
        <p>Browse indexed rental records from a selected dataset.</p>
      </div>

      <section className="panel dataset-toolbar">
        <DatasetSelector label="Search dataset" />
        {selectedDataset && (
          <span className="muted">
            {selectedDataset.vector_records} indexed records
          </span>
        )}
      </section>

      {datasetsLoaded && searchableDatasets.length === 0 && (
        <div className="empty-state">
          <h3>No indexed datasets</h3>
          <p>Upload a CSV in Knowledge Base before searching properties.</p>
        </div>
      )}

      {selectedDatasetId && (
        <>
          <PropertyFilters
            disabled={loading}
            onApply={applyFilters}
          />
          {error && (
            <div className="error-with-action" role="alert">
              <p className="api-error">{error}</p>
              <button
                className="secondary-button"
                disabled={loading}
                onClick={() => void loadProperties()}
                type="button"
              >
                Retry
              </button>
            </div>
          )}
          {loading ? (
            <p className="muted loading-state" role="status">
              Loading property records…
            </p>
          ) : result && result.properties.length > 0 ? (
            <>
              <p className="muted result-count">
                Showing {result.properties.length} of {result.total} records
              </p>
              <div className="property-list">
                {result.properties.map((property) => (
                  <PropertyCard
                    key={property.document_id}
                    onView={openProperty}
                    property={property}
                  />
                ))}
              </div>
              <nav className="pagination" aria-label="Property result pages">
                <button
                  className="secondary-button"
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  type="button"
                >
                  Previous
                </button>
                <span>Page {page} of {pageCount}</span>
                <button
                  className="secondary-button"
                  disabled={page >= pageCount || loading}
                  onClick={() => setPage((current) => current + 1)}
                  type="button"
                >
                  Next
                </button>
              </nav>
            </>
          ) : !error && !loading ? (
            <div className="empty-state">
              <h3>No matching properties</h3>
              <p>Try changing or clearing the filters.</p>
            </div>
          ) : null}
        </>
      )}

      {detailLoading && (
        <p className="muted" role="status">Loading source record…</p>
      )}
      {selectedProperty && (
        <div
          className="modal-backdrop"
          onClick={() => setSelectedProperty(null)}
          role="presentation"
        >
          <section
            aria-labelledby="property-detail-title"
            aria-modal="true"
            className="detail-dialog"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="section-title-row">
              <div>
                <p className="eyebrow">SOURCE RECORD {selectedProperty.property_id}</p>
                <h3 id="property-detail-title">
                  {selectedProperty.address ?? 'Property details'}
                </h3>
              </div>
              <button
                aria-label="Close property details"
                className="secondary-button"
                onClick={() => setSelectedProperty(null)}
                type="button"
              >
                Close
              </button>
            </div>
            <pre className="source-content">{selectedProperty.content}</pre>
            <dl className="property-facts">
              <div><dt>Type</dt><dd>{selectedProperty.type ?? 'Not available'}</dd></div>
              <div><dt>Bedrooms</dt><dd>{selectedProperty.bedrooms ?? 'Not available'}</dd></div>
              <div><dt>Bathrooms</dt><dd>{selectedProperty.bathrooms ?? 'Not available'}</dd></div>
              <div><dt>Rental price</dt><dd>{selectedProperty.price ?? 'Not available'}</dd></div>
              <div><dt>Flood risk</dt><dd>{selectedProperty.flood_risk ?? 'Not available'}</dd></div>
              <div><dt>New home</dt><dd>{selectedProperty.is_new_home === null ? 'Not available' : selectedProperty.is_new_home ? 'Yes' : 'No'}</dd></div>
              <div><dt>LAUA</dt><dd>{selectedProperty.laua ?? 'Not available'}</dd></div>
              <div><dt>Crime score weight</dt><dd>{selectedProperty.crime_score_weight ?? 'Not available'}</dd></div>
            </dl>
          </section>
        </div>
      )}
    </>
  );
}
