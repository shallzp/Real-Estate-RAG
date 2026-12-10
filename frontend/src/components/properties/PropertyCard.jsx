function display(value) {
  if (value === null || value === undefined || value === '') {
    return 'Not available';
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

export default function PropertyCard({ property, onView }) {
  return (
    <article className="property-card">
      <div className="property-card-heading">
        <div>
          <h3>{display(property.address)}</h3>
        </div>
        <span className="status-badge">
          {display(property.type)}
        </span>
      </div>
      <p className="property-price">
        {display(property.price)}
        <span>Rental price</span>
      </p>
      <dl className="property-card-amenities">
        <div>
          <dt className="visually-hidden">Bedrooms</dt>
          <dd>
            <svg aria-hidden="true" fill="none" viewBox="0 0 24 24">
              <path d="M3 19V6m0 9h18v4M3 11h18a2 2 0 0 1 2 2v2" />
              <path d="M7 11V8a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3" />
            </svg>
            <span>{display(property.bedrooms)}</span>
            <span className="property-card-amenity-label">beds</span>
          </dd>
        </div>
        <div>
          <dt className="visually-hidden">Bathrooms</dt>
          <dd>
            <svg aria-hidden="true" fill="none" viewBox="0 0 24 24">
              <path d="M3 11h18v3a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5v-3Z" />
              <path d="M5 11V6a2 2 0 0 1 4 0M7 19v2m10-2v2" />
            </svg>
            <span>{display(property.bathrooms)}</span>
            <span className="property-card-amenity-label">baths</span>
          </dd>
        </div>
      </dl>
      <button
        className="property-card-action"
        onClick={() => onView(property)}
        type="button"
      >
        View source record
      </button>
    </article>
  );
}
