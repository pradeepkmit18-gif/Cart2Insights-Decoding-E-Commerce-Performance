# Cart2Insights — Decoding E-Commerce Performance

**E-Commerce Business Intelligence & Analytics Dashboard**

Cart2Insights is an end-to-end data analytics project built using the Olist Brazilian e-commerce dataset. It converts historical transaction data into interactive dashboards and actionable business recommendations for sales, customer experience, delivery operations, product and seller performance, and payment behavior.

The application combines Python, Pandas, MySQL, SQLAlchemy, Plotly and Streamlit to support data-driven business decisions.

## 1. Business Objectives

- Track gross sales, orders, customers, sellers and average order value.
- Understand customer distribution, purchasing behavior and retention.
- Monitor order completion, cancellations and delivery reliability.
- Identify high-performing and declining product categories.
- Evaluate seller revenue contribution and service performance.
- Analyze payment preferences, installments and customer reviews.
- Compare business performance across equivalent year-wise periods.
- Identify potential sales opportunities and operational risks.
- Demonstrate estimated profit/loss using adjustable cost assumptions.
- Generate rule-based business recommendations for management.

## 2. Dataset

**Source:** Olist Brazilian E-Commerce Public Dataset (Kaggle): https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

The dataset contains historical marketplace transactions from 2016 to 2018, including orders, customers, items, sellers, products, payments, reviews, geolocation and product category translations.

Data coverage differs across years. Currency values in the source data are Brazilian reais (R$); they are not converted into Indian rupees.

### MySQL Tables

Database name: `cart2insights`

| Table | Description |
|---|---|
| `olist_orders_dataset` | Order status, purchase and delivery timestamps, and engineered delivery metrics |
| `olist_order_items_dataset` | Order items, products, sellers, price, freight and total amount |
| `olist_customers_dataset` | Customer identifiers and locations |
| `olist_products_dataset` | Product attributes and category information |
| `olist_sellers_dataset` | Seller identifiers and locations |
| `olist_order_payments_dataset` | Payment methods, installments and payment amounts |
| `olist_order_reviews_dataset` | Customer review scores and feedback |
| `olist_geolocation_dataset` | Postal-code and geographical information |
| `product_category_name_translation` | Portuguese-to-English product category mapping |

Refer to the project's ER diagram and data dictionary for the schema and logical relationships.

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Data preparation, automation and application logic |
| Pandas | Data cleaning, grouping, aggregation and transformation |
| NumPy | Numerical operations and feature engineering where used in notebooks |
| MySQL | Relational database and analytical SQL queries |
| SQLAlchemy | Python database connectivity and parameterized SQL execution |
| PyMySQL | MySQL database driver |
| Streamlit | Interactive dashboard and user interface |
| Plotly | Interactive charts and analytical visualizations |
| Jupyter Notebook | Data cleaning, exploration and analysis |
| MySQL Workbench | Database administration and SQL validation |

## 4. Project Structure

The project is organized into the following folders:

```text
Cart2Insights/
├── dashboard/          # Streamlit application
├── data/               # Dataset files
│   └── cleaned/       # Cleaned CSV files used for MySQL import
├── docs/               # ER diagram, data dictionary, report and presentation
├── notebooks/          # Data cleaning, exploration and feature engineering
├── scripts/            # Data ingestion and supporting scripts
└── README.md
```

The exact application, notebook and script filenames are those present in the respective folders.

## 5. Data Pipeline and ETL Workflow

```mermaid
flowchart TD
    A[Raw Olist CSV data] --> B[Data cleaning and preprocessing]
    B --> C[Feature engineering and exploration]
    C --> D[Cleaned CSV files]
    D --> E[Python and Pandas data ingestion]
    E --> F[(MySQL cart2insights)]
    F --> G[SQL queries and Pandas analytics]
    G --> H[Streamlit and Plotly dashboard]
    H --> I[Business insights and recommendations]
```

### Extract

Load the source CSV files using Pandas and examine their structure, data types, completeness and relationships.

### Transform

Clean the data, handle missing values and duplicates where appropriate, convert relevant columns to suitable types, and create analytical features such as:

- `total_amount`: item price plus freight value.
- `approval_hours`: time between order purchase and approval.
- `carrier_pickup_days`: derived carrier pickup duration.
- `delivery_days`: derived delivery duration.
- `delivery_delay_days`: difference between actual and estimated delivery dates.
- `delivery_status`: delivery performance classification.
- Payment installment categories and average installment amounts.
- Product volume and product size categories.

See the cleaning notebooks and data dictionary for the exact transformation rules.

### Load

The Python ingestion script reads all cleaned CSV files and uses Pandas `to_sql()` with SQLAlchemy to load them into MySQL. Table names are derived from the CSV filenames.

**Important:** The original ingestion script uses `if_exists="replace"`. Re-running it against a working database may drop and recreate tables, removing existing indexes, constraints and manually corrected data types. Back up the database and preserve or reapply schema definitions and indexes before re-importing. Do not run the ingestion script again if the database is already prepared.

## 6. Dashboard Modules

The application has seven screens: one Home screen and six analytics modules.

### Home

- Project overview and clickable navigation cards.
- Access to the analytics modules through the sidebar.

### Executive Overview

- Gross sales, total orders, unique customers, sellers, average review and average order value.
- Monthly sales trend and business performance charts.
- High-level view of e-commerce activity.

### Customer Analytics

- Unique customers counted using `customer_unique_id`.
- Customer and order distribution by state and city.
- Selected state analysis and geographical purchasing patterns.

### Order & Delivery Analytics

- Total orders, delivered orders, canceled orders and average delivery days.
- Order-status and delivery-status distributions.
- Monthly order trends.
- Independent order and delivery filter panel with search and detail records.
- Analysis of delays, cancellations and related operational risks.

### Product & Seller Analytics

- Product category demand, gross sales and active products and sellers.
- Product, seller and category filters and ranking controls.
- Seller portfolio, category revenue and seller revenue contribution.
- Treemap, bar charts, scatter/bubble plots, trend charts, heatmap and Pareto analysis.
- Delivered-order item records and drill-down details.

### Payment & Review Analytics

- Average review score, most-used payment method and credit-card installment percentage.
- Review-score distribution and payment-method distribution.
- Review scores associated with payment methods.
- Payment and review drill-down details.

### Business Insights & Recommendations

- Independent analysis year and comparison year selectors.
- Equivalent observed dates or full observed-year comparison.
- Gross sales growth, order performance, cancellations and late-delivery rates.
- Potential canceled sales value and gross sales associated with late deliveries.
- Estimated profit/loss and break-even what-if scenarios.
- Seller recognition, monitoring, investigation and priority review classifications.
- Category sales declines and product-level year-wise sales comparisons.
- Positive and negative customer reviews, repeat purchases and repeat-product purchases.
- Dynamic, rule-based business recommendations and exportable seller/product results.

## 7. Key Analytics and Metric Definitions

| Metric | Definition |
|---|---|
| Gross sales | Sum of recorded item prices and freight charges (`total_amount`) |
| Total orders | Distinct order IDs, or order-table row count where the module assumes one row per order |
| Unique customers | Distinct `customer_unique_id` values linked to orders |
| Average order value | Average total value per qualifying order |
| Cancellation rate | Canceled orders divided by all orders, multiplied by 100 |
| Late delivery rate | Late delivered orders divided by delivered orders with known delivery outcomes, multiplied by 100 |
| Revenue growth | (Current gross sales − prior gross sales) / prior gross sales × 100 |
| Repeat customer rate | Identified customers with at least two distinct delivered orders in the period divided by identified delivered customers × 100 |
| Estimated scenario result | Delivered gross sales minus assumed costs |

The Executive Overview aggregates recorded item values across order statuses. Product & Seller Analytics and Business Insights use delivered sales for their revenue metrics. Therefore, revenue values should be compared only when the calculation scope and dates match.

Order-level and item-level counts have different meanings. A single order can contain multiple products, sellers or payment records. The application uses distinct counts and separate aggregations where appropriate to reduce double counting.

## 8. Database Design and Performance

Key logical joins include:

- Orders to customers using `customer_id`.
- Orders to items, payments and reviews using `order_id`.
- Order items to products using `product_id`.
- Order items to sellers using `seller_id`.
- Products to category translations using `product_category_name`.

The ER diagram documents logical relationships. The presence of a logical key or join does not necessarily mean that MySQL enforces a primary or foreign key constraint.

The project uses:

- Parameterized SQL queries.
- Appropriate indexes for purchase timestamps and commonly used lookup/join columns.
- Corrected column types for important IDs, payment types and timestamps where configured.
- Cached database engine using `st.cache_resource`.
- Cached data retrieval in the Product & Seller and Business Insights modules using `st.cache_data`.
- Session-state management for persistent navigation and date filters.
- Form-based search and staged filters where implemented.
- An inclusive date range using an exclusive next-day upper bound:

```sql
WHERE o.order_purchase_timestamp >= :start_date
  AND o.order_purchase_timestamp < DATE_ADD(:end_date, INTERVAL 1 DAY)
```

Index definitions and constraints should be verified in the target MySQL database using `SHOW INDEX` and `SHOW CREATE TABLE`.

## 9. Installation and Execution

### Prerequisites

- Python 3.10 or newer recommended
- MySQL Server 8.x
- MySQL Workbench (optional, for database setup and verification)
- Olist cleaned CSV files

### Step 1: Open the project folder

Open a terminal in the Cart2Insights root folder.

Optionally create an isolated Python environment (Windows Command Prompt):

```bat
python -m venv .venv
.venv\Scripts\activate.bat
```

### Step 2: Install the required packages

```bash
python -m pip install streamlit pandas sqlalchemy pymysql plotly numpy
```

For notebook exploration and statistical analysis, if needed:

```bash
python -m pip install jupyter scipy matplotlib seaborn
```

### Step 3: Prepare MySQL

Start MySQL Server. If the project database has not already been created:

```sql
CREATE DATABASE IF NOT EXISTS cart2insights;
```

Use the supplied database dump, if available, or execute the cleaned-data ingestion script in the `scripts` folder after configuring its CSV directory and local database credentials.

If using the CSV import method, apply the project's database type corrections, indexes and any intended constraints after loading. Verify that the required tables and engineered columns match the data dictionary.

### Step 4: Configure connectivity

Open the Streamlit Python file in the `dashboard` folder and configure the local connection in the `get_engine()` function:

- Host: `localhost`
- Port: `3306`
- Database: `cart2insights`
- Username: your MySQL username
- Password: your MySQL password

Never share real passwords in documentation, public repositories or submission archives. Configure credentials locally. For a shared or deployed version, refactor credential handling to use environment variables or Streamlit secrets rather than hardcoding credentials.

### Step 5: Run the dashboard

If the Streamlit file is named `app.py`, run this from the project root:

```bash
python -m streamlit run dashboard/app.py
```

If the application has a different filename, replace `dashboard/app.py` with its actual relative path.

Open the local URL shown in the terminal (normally `http://localhost:8501`).

### Step 6: Use the dashboard

1. Navigate to an analytics module from the Home screen or sidebar.
2. Select a global date range for the five original analytics modules.
3. Explore KPIs, charts and available search filters.
4. Open Business Insights for independent year comparisons and recommendations.
5. Use the seller and product filters to investigate specific performance issues.

## 10. Example Business Findings

The following are example results observed in the dashboard using 5 January to 17 October in both 2017 and 2018. They are tied to that selection, not hardcoded targets.

| Finding | Business recommendation |
|---|---|
| Delivered gross sales increased by 81.3% to R$ 8.34 million | Maintain product availability and prepare for higher order volumes |
| Late delivery rate increased from 3.67% to 7.78% | Investigate carriers, seller dispatch and delivery routes |
| 333 canceled orders had R$ 49,774.69 in recorded item value across 243 orders | Investigate avoidable cancellations and missed sales opportunities |
| Repeat customer rate declined from 2.67% to 2.09% | Strengthen retention and customer experience |
| Health & Beauty led known categories with R$ 859,217.73 in gross sales | Evaluate inventory and promotional opportunities |
| Computers showed a substantial year-wise gross sales decline | Investigate product volume, price mix, seller activity and order outcomes |
| 36 sellers met recognition criteria and 39 met priority-review criteria at a 30-observation setting | Recognize strong service and investigate high-value sellers associated with service concerns |

The year-wise dashboard uses observed purchase-date bounds. Equal calendar dates do not guarantee complete data coverage; compare complete or otherwise verified equivalent sales windows before drawing conclusions about demand.

## 11. Data Analytics Techniques

- **Descriptive analytics:** KPIs, distributions and summary charts.
- **Comparative analytics:** Year-over-year and category/product comparisons.
- **Diagnostic analytics:** Identify patterns and candidate causes requiring investigation.
- **Prescriptive analytics:** Transparent rule-based management recommendations.
- **What-If analysis:** Profit, loss and break-even scenarios using adjustable cost assumptions.

### Statistical analysis (academic requirement)

Where included in the submitted notebooks, the statistical-analysis component should document the hypotheses, assumptions, methodology, test statistics, p-values and business interpretation for one-way ANOVA (category and order value) and the chi-square test of independence (payment method and order status). The Streamlit dashboard itself is not evidence that these tests have been completed; include the executed notebook and actual results if required for submission.

## 12. Limitations and Assumptions

- The Olist dataset has no actual product purchase costs, marketplace commissions, operating expenses, taxes or complete refund-cost information. The profit/loss simulator is illustrative, not actual accounting profit or a forecast.
- Recorded canceled item value is a potential sales opportunity, not a confirmed financial loss. Sales on late delivered orders were not automatically lost.
- Seller review rules and minimum sample sizes are illustrative project assumptions, not official Olist policies. Review responsibility before assigning any formal warning.
- Reviews are associated with orders and may reflect carriers or multiple products; they do not prove seller-specific responsibility.
- Repeat purchasing is a loyalty indicator, not proof of satisfaction.
- Inventory stock levels, competitor pricing and actual cost data are unavailable, so category and product declines identify areas for investigation rather than a confirmed root cause.
- The Business Insights module uses rule-based recommendations, not predictive machine learning.
- Monetary values should be labeled in Brazilian reais (R$). Check any legacy currency labels in the dashboard before submission.

## 13. Documentation

The project documentation includes the following supporting materials, maintained in the `docs` folder as applicable:

- Entity Relationship (ER) Diagram
- Data Dictionary
- Final Project Report
- Final Presentation
- Business Insights and Recommendations Presentation Guide

Refer to the data cleaning and analysis notebooks for preprocessing decisions, and to the Python scripts and dashboard source for ingestion and SQL logic.

## 14. Future Enhancements

- Integrate real product costs and marketplace commissions for accurate profitability reporting.
- Add inventory and refund information for deeper root cause analysis.
- Introduce demand forecasting and customer churn or retention models using suitable data.
- Implement additional data-quality validations and database constraints.
- Add secure deployment configuration and automated data refresh.
- Add formal dashboard testing and query-performance monitoring.

## 15. Conclusion

Cart2Insights transforms raw e-commerce transaction data into useful business intelligence through a complete data preparation, database, visualization and analytics workflow. The dashboard supports management in understanding sales growth, operational performance, customer retention and product and seller opportunities.

**Dataset credit:** Olist, Brazilian E-Commerce Public Dataset. This project is developed for educational and analytical purposes. Observe the source dataset terms and do not publish confidential credentials.
