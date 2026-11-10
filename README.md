# MessMind
### Smart Food Service and Mess Management System
## 1. Project Overview
MessMind is a database-driven food service and management system designed to manage and monitor food-related operations across different types of food service establishments, including hostel messes, hotels, restaurants and cafes.

The system maintains information about organizations, outlets, customers, staff, menus, food items, ingredients, suppliers, purchases, customer orders, meal sessions, food waste and customer feedback.

Its main purpose is to organise food service operations, maintain accurate records, monitor inventory and support data-driven decision-making.

## 2. Project Objectives

- Manage multiple food service organizations and outlets.
- Maintain customer and staff records.
- Manage menus, food items and meal sessions.
- Monitor ingredient stock and reorder levels.
- Maintain supplier and purchase records.
- Record customer orders and attendance.
- Track food preparation, consumption and wastage.
- Collect and analyse customer feedback.
- Generate useful operational and analytical reports.

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| MySQL 8.0 | Database management |
| MySQL Workbench | Database development and execution |
| SQL | Database queries and operations |
| Visual Studio Code | SQL file editing and project organisation |

## 4. Database Modules

### Organization and Outlet Management
Stores organization details and manages multiple outlets.

### Customer and Staff Management
Maintains customer information, staff details and related records.

### Menu Management
Stores menus, menu items, categories, prices and availability.

### Inventory Management
Tracks ingredients, available quantities and reorder levels.

### Supplier and Purchase Management
Maintains supplier information and purchase transactions.

### Order Management
Records customer orders, order items, quantities and prices.

### Meal Management
Maintains meal types, meal sessions and attendance records.

### Food Waste Management
Records prepared, consumed and wasted food quantities.

### Feedback Management
Stores customer ratings and comments.

## 5. SQL Concepts Implemented

The project demonstrates the following database concepts:

- Database creation and table creation
- Primary keys and foreign keys
- Constraints and data validation
- INSERT, UPDATE and DELETE operations
- SELECT queries and filtering
- Aggregate functions
- GROUP BY and HAVING
- Joins
- Subqueries
- Stored procedures
- Stored functions
- Database triggers
- Views
- Analytical queries
- Referential integrity

## 6. Project Folder Structure

```text
MessMind/
│
├── database/
│   ├── 01_create_database.sql
│   ├── 02_create_tables.sql
│   ├── 03_constraints.sql
│   └── 04_sample_data.sql
│
├── queries/
│   ├── basic_queries.sql
│   ├── joins.sql
│   ├── subqueries.sql
│   └── analytics.sql
│
├── procedures/
│   └── 01_stored_procedures.sql
│
├── functions/
│   └── 01_functions.sql
│
├── triggers/
│   └── 01_triggers.sql
│
├── views/
│   └── 01_views.sql
│
├── tests/
│   └── 01_validation_tests.sql
│
├── diagrams/
│   ├── MessMind_ER_Diagram.mwb
│   └── MessMind_ER_Diagram.png
│
├── screenshots/
│
└── README.md
```

## 7. Database Setup and Execution

### Prerequisites

- MySQL Server 8.0 or later
- MySQL Workbench
- Visual Studio Code (optional, for editing SQL files)

### Installation Steps

1. Install and configure MySQL Server.
2. Open MySQL Workbench and connect to the MySQL server.
3. Open the SQL scripts from the project folder.
4. Execute the database scripts in the following order:

   1. `01_create_database.sql`
   2. `02_create_tables.sql`
   3. `03_constraints.sql`
   4. `04_sample_data.sql`

5. Execute the query files.
6. Create stored procedures, functions, triggers and views.
7. Execute the validation test file.
8. Verify the database tables and relationships.

**Note:** Execute the database setup scripts in order. Avoid rerunning sample-data scripts without checking for existing records.

## 8. Expected Outcomes

MessMind provides a structured database foundation for food service management. It helps maintain organised records, monitor inventory, track food waste, manage orders and analyse customer feedback.

The database is designed to support different food service business types through an organization and outlet-based structure.

## 9. Future Scope

The project can be extended with:

- A web-based management dashboard.
- Customer and staff login systems.
- Automated inventory notifications.
- Food demand forecasting.
- Advanced food waste analytics.
- Online ordering and payment integration.
- Role-based access control.
- Multi-outlet performance dashboards.

## 10. Project Team

**Project Name:** MessMind

**Project Type:** MCA Academic Database Project

**Team Members:** To be added.

**Institution:** Thapar Institute of Engineering & Technology

---

*MessMind: Smarter management of food service operations through database technology.*