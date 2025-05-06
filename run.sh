#!/bin/bash

set -e

NETWORK_NAME="p2pnet"
PEER_COUNT=${2:-2}  # Default to 2 peers if not provided

function build() {
    echo "🔧 Building Docker images..."
    docker compose build
}

function up() {
    echo "🚀 Starting network with $PEER_COUNT peers..."
    docker compose up --scale node=$PEER_COUNT -d
}

function down() {
    echo "🧹 Stopping and cleaning up..."
    docker compose down --volumes --remove-orphans
}

function logs() {
    docker compose logs -f --tail=50
}

function restart() {
    down
    build
    up
}

function help_menu() {
    echo ""
    echo "Usage: ./manage_network.sh [command] [peer_count]"
    echo ""
    echo "Commands:"
    echo "  build        Build all Docker images"
    echo "  up [n]       Start network with n peer nodes (default: 2)"
    echo "  down         Stop and remove all containers"
    echo "  logs         Tail logs for all services"
    echo "  restart [n]  Rebuild and restart the network with n peers"
    echo "  help         Show this help menu"
    echo ""
}

case "$1" in
    build) build ;;
    up) up ;;
    down) down ;;
    logs) logs ;;
    restart) restart ;;
    help | *) help_menu ;;
esac
