function display(value) {
  if (value === null || value === undefined || value === '') {
    return 'Not available';
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

export default function PropertyCard({ property, onView }) {
  const description =
    property.property_type_full_description || property.content;

  return (
    <article className="property-card">
      <div className="property-card-heading">
        <div>
          <p className="eyebrow">PROPERTY {property.property_id}</p>
          <h3>{display(property.address)}</h3>
        </div>
        <span className="status-badge">
          {display(property.type)}
        </span>
      </div>
      <dl className="property-facts">
        <div><dt>Rental price</dt><dd>{display(property.price)}</dd></div>
        <div><dt>Bedrooms</dt><dd>{display(property.bedrooms)}</dd></div>
        <div><dt>Bathrooms</dt><dd>{display(property.bathrooms)}</dd></div>
        <div><dt>Flood risk</dt><dd>{display(property.flood_risk)}</dd></div>
        <div><dt>New home</dt><dd>{display(property.is_new_home)}</dd></div>
        <div>
          <dt>Crime score weight</dt>
          <dd>{display(property.crime_score_weight)}</dd>
        </div>
      </dl>
      {description && <p className="property-description">{description}</p>}
      <button
        className="text-button"
        onClick={() => onView(property)}
        type="button"
      >
        View source record
      </button>
    </article>
  );
}
