# Research: Python framework for the Web API

### FastAPI
Modern, async-first framework built on Starlette and Pydantic, designed only for APIs.
Very popular for new projects, fast, and generates interactive API documentation from the code.
**Best for:** microservices, APIs for ML/AI models, high-load services, teams comfortable with
type hints and async. **Downside for us:** database, migrations, authentication and admin tools
must be chosen and wired together by the team.

### Django + Django Ninja
Django is a "batteries-included" framework: ORM, migrations, authentication, permissions and an
admin panel are built in. Django Ninja adds a FastAPI-style API layer on top (type hints,
Pydantic schemas, automatic OpenAPI docs).
**Best for:** data-centric business applications (CRUD, users, roles), small teams that want
most of the infrastructure ready out of the box.

### Django REST Framework (DRF)
The most established API toolkit for Django, with a large ecosystem.
**Best for:** large or existing Django projects, complex permission rules.
**Downside for us:** more verbose (serializers, viewsets), heavier to learn, OpenAPI docs need an add-on.

### Flask
Minimal and flexible micro-framework; everything beyond routing is added with extensions.
**Best for:** small services, prototypes, learning.
**Downside for us:** as the project grows, the team has to design the structure and pick
extensions for everything, which needs discipline and experience.

## Proposal
**Django + Django Ninja.**

I chose this option because it provides database access, migrations, authentication and an admin
panel out of the box, so we can focus directly on the platform's data model and API.

Reasons:

1. **The database is the core of the system.** Django ORM + built-in migrations let us model
   projects, deadlines and users as Python classes and evolve the schema safely.
2. **Users and permissions are built in.** A project-management platform will almost certainly
   need logins and roles.
3. **Django Admin works from day one.** Before the frontend is ready, the team (and the manager)
   can view and edit data through the browser.
4. **Modern API code.** Ninja gives FastAPI-like syntax, validation and automatic Swagger
   documentation, which also helps the frontend developers.
5. **Works with any frontend.** The Material Design 3 client only needs a JSON API
   (CORS can be enabled with `django-cors-headers`).
6. **Clear structure and documentation.** Django's conventions keep the project organized,
   and it is one of the best-documented Python frameworks.

**Alternative:** FastAPI is a strong second choice, especially if the API is meant to be a small,
separate service or if the team prefers to choose its own ORM and auth tools.

## Note
I am not 100% sure this is the best choice, because the exact requirements and functionality
of the software product are not yet defined. This proposal is based on what we know so far
(a database and a Web API) and should be reviewed once the requirements are clearer.

## Sources
- https://fastapi.tiangolo.com/
- https://www.djangoproject.com/
- https://django-ninja.dev/
- https://www.django-rest-framework.org/
- https://flask.palletsprojects.com/
- https://m3.material.io/
