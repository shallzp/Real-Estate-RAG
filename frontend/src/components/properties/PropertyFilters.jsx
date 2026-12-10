'use client';

import { useState } from 'react';

const EMPTY_FILTERS = {
  type: [],
  address: [],
  min_bedrooms: '',
  min_bathrooms: '',
  min_price: '',
  max_price: '',
  flood_risk: '',
  is_new_home: '',
  laua: '',
  min_crime_score_weight: '',
  max_crime_score_weight: '',
};

const TEXT_FIELDS = ['flood_risk', 'laua'];
const INTEGER_FIELDS = ['min_bedrooms', 'min_bathrooms'];
const NUMERIC_FIELDS = [
  ...INTEGER_FIELDS,
  'min_price',
  'max_price',
  'min_crime_score_weight',
  'max_crime_score_weight',
];
const BEDROOM_OPTIONS = [
  { label: 'Any', value: '' },
  { label: '1+', value: '1' },
  { label: '2+', value: '2' },
  { label: '3+', value: '3' },
  { label: '4+', value: '4' },
];
const BATHROOM_OPTIONS = [
  { label: 'Any', value: '' },
  { label: '1+', value: '1' },
  { label: '2+', value: '2' },
  { label: '3+', value: '3' },
  { label: '4+', value: '4' },
];

function formatNumber(value) {
  return new Intl.NumberFormat(undefined, {
    maximumFractionDigits: 2,
  }).format(value);
}

function RangeSlider({
  title,
  bounds,
  minValue,
  maxValue,
  onMinChange,
  onMaxChange,
  disabled,
  className,
}) {
  const { minimum, maximum } = bounds;
  const hasBounds = Number.isFinite(minimum) && Number.isFinite(maximum);

  if (!hasBounds) {
    return (
      <fieldset className={`property-range-filter ${className}`}>
        <legend>{title}</legend>
        <p className="property-range-unavailable">No range data available</p>
      </fieldset>
    );
  }

  const lower = minValue === '' ? minimum : Number(minValue);
  const upper = maxValue === '' ? maximum : Number(maxValue);
  const span = maximum - minimum;
  const logarithmicPriceScale = title === 'Rental price' && span > 10000;
  const sliderSteps = 1000;
  const toSliderValue = (value) => {
    if (span <= 0) return 0;
    if (logarithmicPriceScale) {
      return (
        (Math.log1p(value - minimum) / Math.log1p(span)) * sliderSteps
      );
    }
    return value;
  };
  const fromSliderValue = (value) => {
    if (!logarithmicPriceScale) return value;
    return minimum + Math.expm1((value / sliderSteps) * Math.log1p(span));
  };
  const lowerSliderValue = toSliderValue(lower);
  const upperSliderValue = toSliderValue(upper);
  const minPercent = logarithmicPriceScale
    ? (lowerSliderValue / sliderSteps) * 100
    : span > 0
      ? ((lower - minimum) / span) * 100
      : 0;
  const maxPercent = logarithmicPriceScale
    ? (upperSliderValue / sliderSteps) * 100
    : span > 0
      ? ((upper - minimum) / span) * 100
      : 100;
  const step = Math.max(span / 100, title === 'Rental price' ? 1 : 0.1);
  const sliderDisabled = disabled || span <= 0;

  return (
    <fieldset className={`property-range-filter ${className}`}>
      <legend>{title}</legend>
      <div className="property-range-values">
        <span>Min <strong>{formatNumber(lower)}</strong></span>
        <span>Max <strong>{formatNumber(upper)}</strong></span>
      </div>
      <div className="property-range-slider">
        <span className="property-range-track" />
        <span
          className="property-range-selected"
          style={{
            left: `${minPercent}%`,
            right: `${100 - maxPercent}%`,
          }}
        />
        <input
          aria-label={`Minimum ${title.toLowerCase()}`}
          aria-valuetext={formatNumber(lower)}
          className="property-range-input property-range-min"
          disabled={sliderDisabled}
          max={logarithmicPriceScale ? upperSliderValue : upper}
          min={logarithmicPriceScale ? 0 : minimum}
          onChange={(event) =>
            onMinChange(String(fromSliderValue(Number(event.target.value))))
          }
          step={logarithmicPriceScale ? 1 : step}
          type="range"
          value={logarithmicPriceScale ? lowerSliderValue : lower}
        />
        <input
          aria-label={`Maximum ${title.toLowerCase()}`}
          aria-valuetext={formatNumber(upper)}
          className="property-range-input property-range-max"
          disabled={sliderDisabled}
          max={logarithmicPriceScale ? sliderSteps : maximum}
          min={logarithmicPriceScale ? lowerSliderValue : lower}
          onChange={(event) =>
            onMaxChange(String(fromSliderValue(Number(event.target.value))))
          }
          step={logarithmicPriceScale ? 1 : step}
          type="range"
          value={logarithmicPriceScale ? upperSliderValue : upper}
        />
      </div>
    </fieldset>
  );
}

export default function PropertyFilters({
  filterOptions,
  onApply,
  onClear,
  disabled = false,
  optionsLoading = false,
  optionsError = '',
}) {
  const [values, setValues] = useState(EMPTY_FILTERS);
  const [areaQuery, setAreaQuery] = useState('');
  const [otherType, setOtherType] = useState('');
  const [validationError, setValidationError] = useState('');
  const availableAreas = filterOptions?.areas ?? [];

  function updateField(event) {
    const { name, value } = event.target;
    setValues((current) => ({ ...current, [name]: value }));
    setValidationError('');
  }

  function addArea(value = areaQuery) {
    const query = value.trim().replace(/\s+/g, ' ');
    if (!query) return;
    const area = availableAreas.find(
      (option) => option.toLocaleLowerCase() === query.toLocaleLowerCase(),
    ) ?? query;
    setValues((current) => (
      current.address.some(
        (selected) => selected.toLocaleLowerCase() === area.toLocaleLowerCase(),
      )
        ? current
        : { ...current, address: [...current.address, area] }
    ));
    setAreaQuery('');
  }

  function handleAreaKeyDown(event) {
    if (event.key === 'Enter' && areaQuery.trim()) {
      event.preventDefault();
      addArea();
    }
  }

  function toggleType(type) {
    setValues((current) => ({
      ...current,
      type: current.type.includes(type)
        ? current.type.filter((selected) => selected !== type)
        : [...current.type, type],
    }));
    setValidationError('');
  }

  function selectOtherType(event) {
    const type = event.target.value;
    setOtherType('');
    if (type) toggleType(type);
  }

  function updateRange(field, value) {
    setValues((current) => ({ ...current, [field]: value }));
    setValidationError('');
  }

  function getFilters() {
    const filters = {};
    for (const field of TEXT_FIELDS) {
      const value = values[field].trim();
      if (value) filters[field] = value;
    }

    if (values.type.length > 0) filters.type = values.type;
    if (values.address.length > 0) filters.address = values.address;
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
        (INTEGER_FIELDS.includes(field) ||
          field === 'min_price' ||
          field === 'max_price') &&
        number < 0
      ) {
        return { error: `${field.replaceAll('_', ' ')} cannot be negative.` };
      }
      filters[field] = number;
    }

    const ranges = [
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
    setAreaQuery('');
    setValidationError('');
    onClear();
  }

  const types = filterOptions?.types ?? [];
  const primaryTypes = types.slice(0, 8);
  const otherTypes = types.slice(8);
  const selectedOtherTypes = values.type.filter((type) =>
    otherTypes.includes(type),
  );
  const priceBounds = filterOptions?.price ?? { minimum: null, maximum: null };
  const crimeBounds = filterOptions?.crime_score ?? {
    minimum: null,
    maximum: null,
  };

  return (
    <form className="property-filters" onSubmit={handleSubmit}>
      <div className="filters-heading">
        <h2>Filters</h2>
        <button
          className="filters-clear"
          disabled={disabled}
          onClick={handleClear}
          type="button"
        >
          Clear all
        </button>
      </div>

      {optionsLoading && (
        <p className="property-filter-status filter-options-loading" role="status">
          Loading filter options…
        </p>
      )}
      {optionsError && (
        <p className="api-error filter-options-error" role="alert">
          {optionsError}
        </p>
      )}

      <fieldset className="property-filter-group property-filter-location">
        <legend>Location</legend>
        <div className="property-area-entry">
          <input
            autoComplete="off"
            disabled={disabled || optionsLoading}
            list="property-area-options"
            onChange={(event) => setAreaQuery(event.target.value)}
            onKeyDown={handleAreaKeyDown}
            placeholder="Add an area…"
            value={areaQuery}
          />
          <datalist id="property-area-options">
            {availableAreas.map((area) => (
              <option key={area} value={area} />
            ))}
          </datalist>
          <button
            aria-label="Add area"
            disabled={disabled || !areaQuery.trim()}
            onClick={() => addArea()}
            type="button"
          >
            Add
          </button>
        </div>
        {values.address.length > 0 && (
          <div className="property-area-tags" aria-label="Selected areas">
            {values.address.map((area) => (
              <button
                aria-label={`Remove ${area}`}
                className="property-area-tag"
                key={area}
                onClick={() => setValues((current) => ({
                  ...current,
                  address: current.address.filter((selected) => selected !== area),
                }))}
                type="button"
              >
                {area}<span aria-hidden="true">×</span>
              </button>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset className="property-filter-group property-filter-types">
        <legend>Property type</legend>
        {types.length > 0 ? (
          <div className="property-type-options">
            {primaryTypes.map((type) => (
              <button
                aria-pressed={values.type.includes(type)}
                className={
                  values.type.includes(type)
                    ? 'property-type-option selected'
                    : 'property-type-option'
                }
                disabled={disabled || optionsLoading}
                key={type}
                onClick={() => toggleType(type)}
                type="button"
              >
                {type}
              </button>
            ))}
          </div>
        ) : (
          <p className="property-filter-status">No property types available.</p>
        )}
        {otherTypes.length > 0 && (
          <div className="property-type-other">
            <select
              aria-label="More property types"
              disabled={disabled || optionsLoading}
              onChange={selectOtherType}
              value={otherType}
            >
              <option value="">More property types…</option>
              {otherTypes.map((type) => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>
            {selectedOtherTypes.length > 0 && (
              <div className="property-area-tags" aria-label="Additional selected types">
                {selectedOtherTypes.map((type) => (
                  <button
                    aria-label={`Remove ${type}`}
                    className="property-area-tag"
                    key={type}
                    onClick={() => toggleType(type)}
                    type="button"
                  >
                    {type}<span aria-hidden="true">×</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </fieldset>

      <fieldset className="property-filter-group property-filter-bedrooms">
        <legend>Bedrooms</legend>
        <div className="property-choice-options">
          {BEDROOM_OPTIONS.map(({ label, value }) => (
            <button
              aria-pressed={values.min_bedrooms === value}
              className={
                values.min_bedrooms === value
                  ? 'property-choice-option selected'
                  : 'property-choice-option'
              }
              disabled={disabled}
              key={label}
              onClick={() => updateRange('min_bedrooms', value)}
              type="button"
            >
              {label}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="property-filter-group property-filter-bathrooms">
        <legend>Bathrooms</legend>
        <div className="property-choice-options">
          {BATHROOM_OPTIONS.map(({ label, value }) => (
            <button
              aria-pressed={values.min_bathrooms === value}
              className={
                values.min_bathrooms === value
                  ? 'property-choice-option selected'
                  : 'property-choice-option'
              }
              disabled={disabled}
              key={label}
              onClick={() => updateRange('min_bathrooms', value)}
              type="button"
            >
              {label}
            </button>
          ))}
        </div>
      </fieldset>

      <RangeSlider
        bounds={priceBounds}
        className="property-filter-price"
        disabled={disabled || optionsLoading}
        maxValue={values.max_price}
        minValue={values.min_price}
        onMaxChange={(value) => updateRange('max_price', value)}
        onMinChange={(value) => updateRange('min_price', value)}
        title="Rental price"
      />
      <RangeSlider
        bounds={crimeBounds}
        className="property-filter-crime"
        disabled={disabled || optionsLoading}
        maxValue={values.max_crime_score_weight}
        minValue={values.min_crime_score_weight}
        onMaxChange={(value) => updateRange('max_crime_score_weight', value)}
        onMinChange={(value) => updateRange('min_crime_score_weight', value)}
        title="Crime score"
      />

      <details className="property-filter-advanced">
        <summary>More filters</summary>
        <div className="property-filter-advanced-grid">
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
        </div>
      </details>

      {validationError && (
        <p className="api-error filter-validation-error" role="alert">
          {validationError}
        </p>
      )}
      <div className="filter-actions filter-submit">
        <button disabled={disabled || optionsLoading} type="submit">
          Apply filters
        </button>
      </div>
    </form>
  );
}
