export type IngestionStatus =
  | 'completed'
  | 'completed_with_errors'
  | 'rejected';

export type ValidationIssue = {
  code: string;
  message: string;
  row: number | null;
  column: string | null;
};

export type IngestionResponse = {
  dataset_id: string;
  filename: string;
  total_records: number;
  valid_records: number;
  invalid_records: number;
  duplicate_records: number;
  validation_errors: ValidationIssue[];
  ingestion_status: IngestionStatus;
};

export type DatasetSummary = {
  dataset_id: string;
  filename: string;
  total_records: number;
  valid_records: number;
  invalid_records: number;
  duplicate_records: number;
  vector_records: number;
  ingestion_status: IngestionStatus;
  created_at: string;
};

export type DatasetListResponse = {
  datasets: DatasetSummary[];
  total: number;
  page: number;
  page_size: number;
};

export type DatasetDetails = DatasetSummary;

export type DatasetDeleteResponse = {
  dataset_id: string;
  deleted: boolean;
  vector_records_deleted: number;
};

export type PropertyFilters = {
  type?: string[];
  min_bedrooms?: number;
  max_bedrooms?: number;
  min_bathrooms?: number;
  max_bathrooms?: number;
  min_price?: number;
  max_price?: number;
  flood_risk?: string;
  is_new_home?: boolean;
  laua?: string;
  min_crime_score_weight?: number;
  max_crime_score_weight?: number;
  address?: string[];
};

export type PropertyNumericRange = {
  minimum: number | null;
  maximum: number | null;
};

export type PropertyFilterOptions = {
  types: string[];
  areas: string[];
  price: PropertyNumericRange;
  crime_score: PropertyNumericRange;
};

export type PropertyRecord = {
  document_id: string;
  property_id: string;
  dataset_id: string;
  type: string | null;
  bedrooms: number | null;
  bathrooms: number | null;
  price: number | null;
  listing_update_date: string | null;
  property_type_full_description: string | null;
  flood_risk: string | null;
  is_new_home: boolean | null;
  laua: string | null;
  crime_score_weight: number | null;
  address: string | null;
  content: string;
  distance: number | null;
  metadata: Record<string, string | number | boolean> | null;
};

export type PropertyListResponse = {
  properties: PropertyRecord[];
  total: number;
  page: number;
  page_size: number;
};

export type ChatSource = {
  property_id: string | null;
  dataset_id: string | null;
  type: string | null;
  bedrooms: number | null;
  bathrooms: number | null;
  price: number | null;
  listing_update_date: string | null;
  property_type_full_description: string | null;
  flood_risk: string | null;
  is_new_home: boolean | null;
  laua: string | null;
  crime_score_weight: number | null;
  address: string | null;
  content: string | null;
  distance: number | null;
  record_id: string | null;
  metadata: Record<string, string | number | boolean> | null;
};

export type ChatResponse = {
  answer: string;
  sources: ChatSource[];
  retrieved_count: number;
  status:
    | 'success'
    | 'insufficient_information'
    | 'insufficient_context'
    | 'invalid_citations';
};
