export default function IngestionStatus({
  result = null,
  selectedFile = null,
  uploading = false,
  refreshError = '',
}) {
  if (uploading) {
    return (
      <section className="ingestion-status" aria-live="polite">
        <p className="muted">Uploading and indexing the selected CSV…</p>
      </section>
    );
  }

  if (!result) {
    return (
      <section className="ingestion-status" aria-live="polite">
        <p className="muted">
          {selectedFile
            ? 'Ready to upload. Processing status will appear here.'
            : 'No upload has been processed in this session.'}
        </p>
      </section>
    );
  }

  const statusLabel = {
    completed: 'Completed',
    completed_with_errors: 'Completed with validation errors',
    rejected: 'Rejected',
  }[result.ingestion_status] ?? result.ingestion_status;

  return (
    <section className="ingestion-status" aria-live="polite">
      <h4>Ingestion result: {statusLabel}</h4>
      <dl className="ingestion-summary">
        <div><dt>File</dt><dd>{result.filename}</dd></div>
        <div><dt>Dataset ID</dt><dd className="break-all">{result.dataset_id}</dd></div>
        <div><dt>Records accepted</dt><dd>{result.valid_records}</dd></div>
        <div><dt>Records rejected</dt><dd>{result.invalid_records}</dd></div>
        <div><dt>Duplicates</dt><dd>{result.duplicate_records}</dd></div>
        <div><dt>Total rows</dt><dd>{result.total_records}</dd></div>
      </dl>
      {refreshError && <p className="api-error" role="alert">{refreshError}</p>}
      {result.validation_errors.length > 0 && (
        <div className="validation-issues">
          <h5>Validation details</h5>
          <ul>
            {result.validation_errors.map((issue, index) => (
              <li key={`${issue.code}-${issue.row ?? 'file'}-${index}`}>
                {issue.row ? `Row ${issue.row}: ` : ''}
                {issue.column ? `${issue.column} — ` : ''}
                {issue.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
