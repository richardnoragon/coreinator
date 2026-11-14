# Core-inator Documentation

This directory contains Core-inator documentation organized by category. See the [project naming and compatibility notes](project-name.md).

## Start Here

| Need | Document |
| --- | --- |
| How to use a specific tool | [Tool guides](tool-guides/README.md) (one per family, with maturity and dependency tables) |
| Who owns what (hub, services, tools) | [Module boundaries](architecture/MODULE_BOUNDARIES.md) |
| Formal contract for future modules | [Hub/Module Contract v1](architecture/HUB_MODULE_CONTRACT_V1.md) |
| Which RFU names must never change | [Compatibility inventory](compatibility/COMPATIBILITY_INVENTORY.md) |
| Changing startup- or compatibility-sensitive code | [Modernization checklist](compatibility/MODERNIZATION_CHECKLIST.md) |
| Roadmap execution status | [In-progress plan](roadmap/IN_PROGRESS_EXECUTION_PLAN.md), [planned work](roadmap/PLANNED_EXECUTION_PLAN.md) |
| Built-in tool inventory (machine-readable) | [tool-capability-matrix.json](tool-capability-matrix.json) |

## Directory Structure

### 🧭 tool-guides/
- **Operational guides** for the ten tool families: purpose, inputs, outputs, dependencies, safety notes and common errors

### 🧱 architecture/
- **Module boundaries**, shared services and the component architecture documents

### ♻️ compatibility/
- **Compatibility inventory** of the preserved RFU identifiers, and the **modernization checklist**


### 📊 reports/
- **Integration Reports**: Success reports for various module integrations
- **Implementation Reports**: Completion reports for major features
- **Progress Reports**: Development progress tracking
- **Audit Reports**: Workspace and code audit results

### 🔧 technical/
- **Architecture Documentation**: System design and technical specifications
- **Network Transfer Documentation**: Technical guides for network functionality
- **Code Review Plans**: Technical remediation and improvement plans

### 📚 implementation/
- **Implementation Plans**: Step-by-step implementation guides
- **Integration Plans**: Module integration strategies
- **Feature Addition Plans**: Plans for adding new features

### 👥 user_guides/
- **User Manuals**: End-user documentation
- **Security Guides**: Security feature usage guides
- **Setup Guides**: Installation and configuration guides

### 🔄 migration/
- **Migration Reports**: Module migration documentation
- **Architecture Diagrams**: Visual system representations

### 📖 api/
- **API Documentation**: Developer reference materials

### 🏗️ developer/
- **Developer Guides**: Development environment setup
- **Contribution Guidelines**: Development workflow documentation

## File Categories

### Reports (docs/reports/)
- Integration success reports
- Implementation completion reports
- Progress tracking documents
- System audit results

### Technical Documentation (docs/technical/)
- System architecture specifications
- Network functionality documentation
- Code review and remediation plans

### Implementation Guides (docs/implementation/)
- Feature implementation plans
- Module integration strategies
- Development roadmaps

### User Documentation (docs/user_guides/)
- End-user manuals
- Security feature guides
- Configuration instructions

## Quick Links

- [Main README](../README.md) - Project overview
- [User Guide](user_guides/) - User documentation
- [Technical Docs](technical/) - Developer documentation
- [Implementation Plans](implementation/) - Development guides
- [Reports](reports/) - Project status and completion reports
