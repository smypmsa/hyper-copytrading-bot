#!/bin/bash

# Production Deployment Script for Hyperliquid Copy Trading Bot
# This script automates the production deployment process with proper validation

set -euo pipefail

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DEPLOYMENT_DIR="$PROJECT_ROOT/deployment"
DOCKER_DIR="$DEPLOYMENT_DIR/docker"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."

    # Check if docker is installed and running
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        exit 1
    fi

    if ! docker info &> /dev/null; then
        log_error "Docker is not running"
        exit 1
    fi

    # Check if docker-compose is available
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        log_error "Docker Compose is not available"
        exit 1
    fi

    # Check if python is available for validation
    if ! command -v python3 &> /dev/null; then
        log_error "Python 3 is not installed"
        exit 1
    fi

    log_success "Prerequisites check passed"
}

# Parse command line arguments
parse_arguments() {
    ENVIRONMENT="production"
    SKIP_VALIDATION=false
    SKIP_BACKUP=false
    DRY_RUN=false
    FORCE=false

    while [[ $# -gt 0 ]]; do
        case $1 in
            --environment)
                ENVIRONMENT="$2"
                shift 2
                ;;
            --skip-validation)
                SKIP_VALIDATION=true
                shift
                ;;
            --skip-backup)
                SKIP_BACKUP=true
                shift
                ;;
            --dry-run)
                DRY_RUN=true
                shift
                ;;
            --force)
                FORCE=true
                shift
                ;;
            --help)
                show_help
                exit 0
                ;;
            *)
                log_error "Unknown argument: $1"
                show_help
                exit 1
                ;;
        esac
    done
}

show_help() {
    cat << EOF
Production Deployment Script

Usage: $0 [OPTIONS]

Options:
    --environment ENV     Target environment (default: production)
    --skip-validation     Skip pre-deployment validation
    --skip-backup         Skip database backup
    --dry-run            Show what would be done without executing
    --force              Force deployment even with warnings
    --help               Show this help message

Examples:
    $0                           # Standard production deployment
    $0 --environment staging     # Deploy to staging
    $0 --dry-run                 # Preview deployment steps
    $0 --skip-validation --force # Force deployment without validation

EOF
}

# Pre-deployment validation
run_validation() {
    if [[ "$SKIP_VALIDATION" == "true" ]]; then
        log_warning "Skipping pre-deployment validation"
        return 0
    fi

    log_info "Running pre-deployment validation..."

    cd "$PROJECT_ROOT"

    # Create validation report
    VALIDATION_REPORT="validation_report_$(date +%Y%m%d_%H%M%S).json"

    if [[ "$DRY_RUN" == "true" ]]; then
        log_info "DRY RUN: Would run validation command"
        return 0
    fi

    # Run validation script
    if python3 scripts/validate_deployment.py \
        --environment "$ENVIRONMENT" \
        --output "$VALIDATION_REPORT" \
        --verbose; then
        log_success "Pre-deployment validation passed"
    else
        VALIDATION_EXIT_CODE=$?
        log_error "Pre-deployment validation failed (exit code: $VALIDATION_EXIT_CODE)"

        if [[ "$FORCE" == "true" ]]; then
            log_warning "Forcing deployment despite validation failures"
        else
            log_error "Deployment aborted. Use --force to override or fix validation issues."
            exit 1
        fi
    fi
}

# Backup existing database
backup_database() {
    if [[ "$SKIP_BACKUP" == "true" ]]; then
        log_warning "Skipping database backup"
        return 0
    fi

    log_info "Creating database backup..."

    # Get database path from environment or use default
    DB_PATH="${DATABASE_PATH:-./hyperliquid_bot.db}"

    if [[ ! -f "$DB_PATH" ]]; then
        log_warning "Database file not found at $DB_PATH, skipping backup"
        return 0
    fi

    BACKUP_DIR="${BACKUP_DIR:-./backups}"
    BACKUP_FILE="$BACKUP_DIR/hyperliquid_bot_$(date +%Y%m%d_%H%M%S).db"

    if [[ "$DRY_RUN" == "true" ]]; then
        log_info "DRY RUN: Would backup $DB_PATH to $BACKUP_FILE"
        return 0
    fi

    # Create backup directory
    mkdir -p "$BACKUP_DIR"

    # Copy database file
    cp "$DB_PATH" "$BACKUP_FILE"

    if [[ -f "$BACKUP_FILE" ]]; then
        log_success "Database backed up to $BACKUP_FILE"
    else
        log_error "Database backup failed"
        exit 1
    fi
}

# Check environment file
check_environment_file() {
    log_info "Checking environment configuration..."

    ENV_FILE="$DEPLOYMENT_DIR/.env.$ENVIRONMENT"

    if [[ ! -f "$ENV_FILE" ]]; then
        log_error "Environment file not found: $ENV_FILE"
        log_info "Copy and customize the template: cp $DEPLOYMENT_DIR/env.$ENVIRONMENT.template $ENV_FILE"
        exit 1
    fi

    # Check for placeholder values
    if grep -q "your_.*_here" "$ENV_FILE"; then
        log_error "Environment file contains placeholder values. Please customize $ENV_FILE"
        exit 1
    fi

    log_success "Environment configuration validated"
}

# Build and deploy containers
deploy_containers() {
    log_info "Deploying containers..."

    cd "$DOCKER_DIR"

    # Set environment file
    export COMPOSE_FILE="docker-compose.$ENVIRONMENT.yml"
    export ENV_FILE="../.env.$ENVIRONMENT"

    if [[ "$DRY_RUN" == "true" ]]; then
        log_info "DRY RUN: Would deploy containers using $COMPOSE_FILE with $ENV_FILE"
        return 0
    fi

    # Stop existing containers gracefully
    log_info "Stopping existing containers..."
    docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" down --timeout 30 || true

    # Build images
    log_info "Building container images..."
    docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build

    # Start containers
    log_info "Starting containers..."
    docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

    # Wait for containers to be ready
    log_info "Waiting for containers to be ready..."
    sleep 30

    # Check container health
    if docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps | grep -q "unhealthy\|Exit"; then
        log_error "Some containers are unhealthy or exited"
        docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=50
        exit 1
    fi

    log_success "Containers deployed successfully"
}

# Post-deployment validation
post_deployment_validation() {
    log_info "Running post-deployment validation..."

    if [[ "$DRY_RUN" == "true" ]]; then
        log_info "DRY RUN: Would run post-deployment checks"
        return 0
    fi

    # Wait for services to fully initialize
    sleep 10

    # Check health endpoints
    HEALTH_URL="http://localhost:${HEALTH_CHECK_PORT:-8080}/health"

    for i in {1..12}; do
        if curl -f -s "$HEALTH_URL" > /dev/null; then
            log_success "Health check endpoint is responding"
            break
        elif [[ $i -eq 12 ]]; then
            log_error "Health check endpoint is not responding after 60 seconds"
            exit 1
        else
            log_info "Waiting for health endpoint to respond... (attempt $i/12)"
            sleep 5
        fi
    done

    # Run validation again to ensure everything is working
    log_info "Running post-deployment system validation..."
    cd "$PROJECT_ROOT"

    if python3 scripts/validate_deployment.py \
        --environment "$ENVIRONMENT" \
        --output "post_deployment_validation_$(date +%Y%m%d_%H%M%S).json"; then
        log_success "Post-deployment validation passed"
    else
        log_error "Post-deployment validation failed"
        exit 1
    fi
}

# Show deployment status
show_status() {
    log_info "Deployment Status:"

    cd "$DOCKER_DIR"
    export COMPOSE_FILE="docker-compose.$ENVIRONMENT.yml"
    export ENV_FILE="../.env.$ENVIRONMENT"

    docker-compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps

    echo ""
    log_info "Service URLs:"
    echo "  Health Check: http://localhost:${HEALTH_CHECK_PORT:-8080}/health"
    echo "  Prometheus: http://localhost:${PROMETHEUS_WEB_PORT:-9090}"
    echo "  Grafana: http://localhost:${GRAFANA_PORT:-3000}"
}

# Main deployment flow
main() {
    echo "🚀 Hyperliquid Copy Trading Bot - Production Deployment"
    echo "======================================================"

    # Parse command line arguments
    parse_arguments "$@"

    log_info "Starting deployment to $ENVIRONMENT environment"

    if [[ "$DRY_RUN" == "true" ]]; then
        log_warning "DRY RUN MODE - No actual changes will be made"
    fi

    # Pre-deployment steps
    check_prerequisites
    check_environment_file
    run_validation
    backup_database

    # Deployment confirmation
    if [[ "$DRY_RUN" != "true" && "$FORCE" != "true" ]]; then
        echo ""
        read -p "Continue with deployment to $ENVIRONMENT? (y/N): " -n 1 -r
        echo ""
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            log_info "Deployment cancelled"
            exit 0
        fi
    fi

    # Main deployment
    deploy_containers
    post_deployment_validation
    show_status

    echo ""
    log_success "🎉 Deployment to $ENVIRONMENT completed successfully!"
    echo ""
    log_info "Next steps:"
    echo "  1. Monitor the health endpoints and logs"
    echo "  2. Verify trading functionality"
    echo "  3. Check monitoring dashboards"
    echo "  4. Test user interactions"
}

# Execute main function
main "$@"