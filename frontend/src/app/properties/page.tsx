'use client';

import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from 'react';
import PropertyCard from '../../components/properties/PropertyCard.jsx';
import PropertyFilters from '../../components/properties/PropertyFilters.jsx';
import { getApiErrorMessage } from '../../services/api/client';
import {
  getProperty,
  getPropertyFilterOptions,
  listProperties,
} from '../../services/api/properties';
import type {
  PropertyFilters as PropertyFilterValues,
  PropertyFilterOptions,
  PropertyListResponse,
  PropertyRecord,
} from '../../services/api/types';
import { useAppData } from '../../store/AppDataProvider';

const DEFAULT_PAGE_SIZE = 12;

export default function PropertiesPage() {
  const {
    datasetsLoaded,
    searchableDatasets,
  } = useAppData();
  const [filters, setFilters] = useState<PropertyFilterValues>({});
  const [filterOptions, setFilterOptions] =
    useState<PropertyFilterOptions | null>(null);
  const [filterOptionsLoading, setFilterOptionsLoading] = useState(false);
  const [filterOptionsError, setFilterOptionsError] = useState('');
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<PropertyListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selectedProperty, setSelectedProperty] = useState<PropertyRecord | null>(
    null,
  );
  const [detailLoading, setDetailLoading] = useState(false);
  const requestId = useRef(0);
  const resultsRef = useRef<HTMLElement>(null);
  const propertyListRef = useRef<HTMLDivElement>(null);

  const loadProperties = useCallback(async () => {
    const currentRequestId = ++requestId.current;
    if (!datasetsLoaded || searchableDatasets.length === 0) {
      setResult(null);
      setLoading(false);
      setError('');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const response = await listProperties({
        page,
        page_size: pageSize,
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
  }, [datasetsLoaded, filters, page, pageSize, searchableDatasets]);

  useEffect(() => {
    if (!datasetsLoaded) return;
    void loadProperties();
    return () => {
      requestId.current += 1;
    };
  }, [datasetsLoaded, loadProperties]);

  useEffect(() => {
    let active = true;
    if (!datasetsLoaded || searchableDatasets.length === 0) {
      setFilterOptions(null);
      setFilterOptionsLoading(false);
      setFilterOptionsError('');
      return () => {
        active = false;
      };
    }

    setFilterOptions(null);
    setFilterOptionsLoading(true);
    setFilterOptionsError('');
    void getPropertyFilterOptions()
      .then((options) => {
        if (active) setFilterOptions(options);
      })
      .catch((requestError) => {
        if (active) setFilterOptionsError(getApiErrorMessage(requestError));
      })
      .finally(() => {
        if (active) setFilterOptionsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [datasetsLoaded, searchableDatasets]);

  useEffect(() => {
    const resultsElement = resultsRef.current;
    const listElement = propertyListRef.current;
    if (!result || !resultsElement || !listElement) return;

    function updatePageSize() {
      const currentList = propertyListRef.current;
      if (!currentList) return;
      const firstCard = currentList.firstElementChild;
      const cardHeight = firstCard?.getBoundingClientRect().height ?? 330;
      const styles = window.getComputedStyle(currentList);
      const columns = styles.gridTemplateColumns
        .trim()
        .split(/\s+/)
        .filter(Boolean).length;
      const rowGap = Number.parseFloat(styles.rowGap) || 14;
      const rows = Math.max(
        1,
        Math.floor((currentList.clientHeight + rowGap) / (cardHeight + rowGap)),
      );
      const nextPageSize = Math.min(100, Math.max(1, columns) * rows);

      if (nextPageSize !== pageSize) {
        setPageSize(nextPageSize);
        setPage(1);
      }
    }

    const observer = new ResizeObserver(updatePageSize);
    observer.observe(resultsElement);
    observer.observe(listElement);
    const frame = window.requestAnimationFrame(updatePageSize);
    return () => {
      observer.disconnect();
      window.cancelAnimationFrame(frame);
    };
  }, [pageSize, result]);

  async function openProperty(property: PropertyRecord) {
    setError('');
    setDetailLoading(true);
    try {
      const record = await getProperty(property.property_id, property.dataset_id);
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

  function clearFilters() {
    setFilters({});
    setPage(1);
  }

  const pageCount = result
    ? Math.max(1, Math.ceil(result.total / result.page_size))
    : 1;
  return (
    <div className="properties-page">
      <div className="page-heading">
        <h2>Properties</h2>
        <p>Browse indexed rental records across all datasets.</p>
      </div>

      <section className="properties-topbar">
        <span className="muted">All indexed datasets</span>
      </section>

      {datasetsLoaded && searchableDatasets.length === 0 && (
        <div className="empty-state">
          <h3>No indexed datasets</h3>
          <p>Upload a CSV in Knowledge Base before searching properties.</p>
        </div>
      )}

      {searchableDatasets.length > 0 && (
        <div className="properties-layout">
          <aside className="properties-sidebar" aria-label="Property filters">
            <PropertyFilters
              disabled={loading || filterOptionsLoading}
              filterOptions={filterOptions}
              optionsError={filterOptionsError}
              optionsLoading={filterOptionsLoading}
              onApply={applyFilters}
              onClear={clearFilters}
            />
          </aside>

          <section
            className="properties-results"
            aria-label="Property search results"
            ref={resultsRef}
          >
            <div className="properties-results-toolbar">
              <p className="muted result-count" role="status">
                {loading && !result
                  ? 'Searching properties…'
                  : `${result?.total ?? 0} properties found`}
              </p>
            </div>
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
                <div className="property-list" ref={propertyListRef}>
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
                <p>Try another address or adjust the filters.</p>
              </div>
            ) : null}
          </section>
        </div>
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
    </div>
  );
}
