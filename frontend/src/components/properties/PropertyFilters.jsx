'use client';

import { useState } from 'react';

const EMPTY_FILTERS = {
  type: '',
  min_bedrooms: '',
  max_bedrooms: '',
  min_bathrooms: '',
  max_bathrooms: '',
  min_price: '',
  max_price: '',
  flood_risk: '',
  is_new_home: '',
  laua: '',
  min_crime_score_weight: '',
  max_crime_score_weight: '',
  address: '',
};

const TEXT_FIELDS = ['type', 'flood_risk', 'laua', 'address'];
const INTEGER_FIELDS = [
  'min_bedrooms',
  'max_bedrooms',
  'min_bathrooms',
  'max_bathrooms',
];
const NON_NEGATIVE_FIELDS = ['min_price', 'max_price'];
const NUMERIC_FIELDS = [
  ...INTEGER_FIELDS,
  ...NON_NEGATIVE_FIELDS,
  'min_crime_score_weight',
  'max_crime_score_weight',
];

export default function PropertyFilters({
  onApply,
  disabled = false,
  compact = false,
}) {
  const [values, setValues] = useState(EMPTY_FILTERS);
  const [validationError, setValidationError] = useState('');

  function updateField(event) {
    const { name, value } = event.target;
    setValues((current) => ({ ...current, [name]: value }));
    setValidationError('');
  }

  function getFilters() {
    const filters = {};
    for (const field of TEXT_FIELDS) {
      const value = values[field].trim();
      if (value) filters[field] = value;
    }

    if (values.is_new_home !== '') {
      filters.is_new_home = values.is_new_home === 'true';
    }

    for (const field of NUMERIC_FIELDS) {
      if (values[field] === '') continue;
      const number = Number(values[field]);
      if (!Number.isFinite(number)) {
        return { error: `${field.replaceAll('_', ' ')} must be a valid number.` };
      }
      if (INTEGER_FIELDS.includes(field) && !Number.isInteger(number)) {
        return { error: `${field.replaceAll('_', ' ')} must be a whole number.` };
      }
      if (
        (INTEGER_FIELDS.includes(field) || NON_NEGATIVE_FIELDS.includes(field)) &&
        number < 0
      ) {
        return { error: `${field.replaceAll('_', ' ')} cannot be negative.` };
      }
      filters[field] = number;
    }

    const ranges = [
      ['min_bedrooms', 'max_bedrooms'],
      ['min_bathrooms', 'max_bathrooms'],
      ['min_price', 'max_price'],
      ['min_crime_score_weight', 'max_crime_score_weight'],
    ];
    for (const [minimum, maximum] of ranges) {
      if (
        filters[minimum] !== undefined &&
        filters[maximum] !== undefined &&
        filters[minimum] > filters[maximum]
      ) {
        return {
          error: `${minimum.replace('min_', '')} minimum cannot exceed its maximum.`,
        };
      }
    }
    return { filters };
  }

  function handleSubmit(event) {
    event.preventDefault();
    const result = getFilters();
    if (result.error) {
      setValidationError(result.error);
      return;
    }
    setValidationError('');
    onApply(result.filters);
  }

  function handleClear() {
    setValues({ ...EMPTY_FILTERS });
    setValidationError('');
    onApply({});
  }

  return (
    <form
      className={`property-filters${compact ? ' compact-filters' : ''}`}
      onSubmit={handleSubmit}
    >
      <div className="filter-grid">
        <label>
          Property type
          <input
            autoComplete="off"
            name="type"
            onChange={updateField}
            placeholder="Apartment"
            value={values.type}
          />
        </label>
        <label>
          Min bedrooms
          <input
            min="0"
            name="min_bedrooms"
            onChange={updateField}
            step="1"
            type="number"
            value={values.min_bedrooms}
          />
        </label>
        <label>
          Max bedrooms
          <input
            min="0"
            name="max_bedrooms"
            onChange={updateField}
            step="1"
            type="number"
            value={values.max_bedrooms}
          />
        </label>
        <label>
          Min bathrooms
          <input
            min="0"
            name="min_bathrooms"
            onChange={updateField}
            step="1"
            type="number"
            value={values.min_bathrooms}
          />
        </label>
        <label>
          Max bathrooms
          <input
            min="0"
            name="max_bathrooms"
            onChange={updateField}
            step="1"
            type="number"
            value={values.max_bathrooms}
          />
        </label>
        <label>
          Min rental price
          <input
            min="0"
            name="min_price"
            onChange={updateField}
            step="any"
            type="number"
            value={values.min_price}
          />
        </label>
        <label>
          Max rental price
          <input
            min="0"
            name="max_price"
            onChange={updateField}
            step="any"
            type="number"
            value={values.max_price}
          />
        </label>
        <label>
          Flood risk category
          <input
            name="flood_risk"
            onChange={updateField}
            placeholder="Exact source category"
            value={values.flood_risk}
          />
        </label>
        <label>
          New home
          <select
            name="is_new_home"
            onChange={updateField}
            value={values.is_new_home}
          >
            <option value="">Any</option>
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </label>
        <label>
          Local authority code
          <input
            name="laua"
            onChange={updateField}
            placeholder="E07000209"
            value={values.laua}
          />
        </label>
        <label>
          Min crime score weight
          <input
            name="min_crime_score_weight"
            onChange={updateField}
            step="any"
            type="number"
            value={values.min_crime_score_weight}
          />
        </label>
        <label>
          Max crime score weight
          <input
            name="max_crime_score_weight"
            onChange={updateField}
            step="any"
            type="number"
            value={values.max_crime_score_weight}
          />
        </label>
        <label className="filter-address">
          Address / area
          <input
            name="address"
            onChange={updateField}
            placeholder="Guildford"
            value={values.address}
          />
        </label>
      </div>
      {validationError && (
        <p className="api-error" role="alert">{validationError}</p>
      )}
      <div className="filter-actions">
        <button disabled={disabled} type="submit">Apply filters</button>
        <button
          className="secondary-button"
          disabled={disabled}
          onClick={handleClear}
          type="button"
        >
          Clear filters
        </button>
      </div>
    </form>
  );
}
