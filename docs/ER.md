# Database ER diagram
```mermaid
erDiagram
    roles ||--o{ users : references
    permissions ||--o{ role_permissions : references
    roles ||--o{ role_permissions : references
    users ||--o{ refresh_tokens : references
    territories ||--o{ user_territories : references
    users ||--o{ user_territories : references
    territories ||--o{ customers : references
    users ||--o{ customers : references
    product_categories ||--o{ products : references
    customers ||--o{ orders : references
    products ||--o{ order_items : references
    orders ||--o{ order_items : references
    users ||--o{ sales_activities : references
    customers ||--o{ sales_activities : references
    customers ||--o{ opportunities : references
    data_sources ||--o{ ingestion_jobs : references
    ingestion_jobs ||--o{ ingestion_errors : references
    ml_models ||--o{ model_runs : references
    model_runs ||--o{ predictions : references
    customers ||--o{ customer_metrics_daily : references
    territories ||--o{ sales_summary_monthly : references
    users ||--o{ reports : references
    users ||--o{ audit_logs : references
```
