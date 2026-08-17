#!/usr/bin/env bash

# ============================================================
#                 Smart MTU Auto Tuner
#                     by amirkateb
# ============================================================

set -u

VERSION="1.0.0"

NETPLAN_DIR="/etc/netplan"
OVERRIDE_FILE="${NETPLAN_DIR}/99-mtu-tuner.yaml"
BACKUP_DIR="/root/mtu-tuner-backups"

TARGET_IP=""
INTERFACE=""
NETPLAN_ID=""
CURRENT_MTU=""
BEST_MTU=""

# ------------------------------------------------------------
# Colors
# ------------------------------------------------------------

RESET="\033[0m"
BOLD="\033[1m"

RED="\033[38;5;196m"
GREEN="\033[38;5;46m"
YELLOW="\033[38;5;226m"
BLUE="\033[38;5;39m"
CYAN="\033[38;5;51m"
MAGENTA="\033[38;5;213m"
GRAY="\033[38;5;245m"
WHITE="\033[38;5;255m"

# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

clear_screen() {
    clear
}

line() {
    printf "${GRAY}────────────────────────────────────────────────────────────${RESET}\n"
}

header() {
    clear_screen

    printf "\n"
    printf "${CYAN}${BOLD}"
    printf "╔══════════════════════════════════════════════════════════╗\n"
    printf "║                                                          ║\n"
    printf "║                 SMART MTU AUTO TUNER                     ║\n"
    printf "║                                                          ║\n"
    printf "║                     by amirkateb                         ║\n"
    printf "║                                                          ║\n"
    printf "╚══════════════════════════════════════════════════════════╝\n"
    printf "${RESET}"

    printf "${GRAY}Version: %s${RESET}\n\n" "$VERSION"
}

pause() {
    printf "\n${GRAY}Press Enter to continue...${RESET}"
    read -r
}

success() {
    printf "${GREEN}[✓] %s${RESET}\n" "$1"
}

info() {
    printf "${BLUE}[i] %s${RESET}\n" "$1"
}

warn() {
    printf "${YELLOW}[!] %s${RESET}\n" "$1"
}

error() {
    printf "${RED}[✗] %s${RESET}\n" "$1"
}

die() {
    error "$1"
    exit 1
}

require_root() {
    if [[ "$EUID" -ne 0 ]]; then
        die "This script must be run as root."
    fi
}

check_dependencies() {
    local missing=()

    for cmd in ping ip grep awk sed cp date mkdir netplan; do
        if ! command -v "$cmd" >/dev/null 2>&1; then
            missing+=("$cmd")
        fi
    done

    if (( ${#missing[@]} > 0 )); then
        error "Missing required commands:"
        printf '  - %s\n' "${missing[@]}"
        exit 1
    fi
}

validate_ipv4() {
    local ip="$1"

    if [[ ! "$ip" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
        return 1
    fi

    local IFS='.'
    read -r a b c d <<< "$ip"

    for octet in "$a" "$b" "$c" "$d"; do
        if (( octet < 0 || octet > 255 )); then
            return 1
        fi
    done

    return 0
}

get_target() {
    printf "${WHITE}Enter destination IPv4 address: ${RESET}"
    read -r TARGET_IP

    if ! validate_ipv4 "$TARGET_IP"; then
        error "Invalid IPv4 address."
        return 1
    fi

    return 0
}

detect_interface() {
    local route

    route="$(ip -4 route get "$TARGET_IP" 2>/dev/null | head -n1)" || return 1

    INTERFACE="$(
        awk '
        {
            for(i=1;i<=NF;i++){
                if($i=="dev"){
                    print $(i+1);
                    exit
                }
            }
        }' <<< "$route"
    )"

    if [[ -z "$INTERFACE" ]]; then
        return 1
    fi

    CURRENT_MTU="$(
        ip link show dev "$INTERFACE" |
        awk '
        {
            for(i=1;i<=NF;i++){
                if($i=="mtu"){
                    print $(i+1);
                    exit
                }
            }
        }'
    )"

    [[ -n "$CURRENT_MTU" ]]
}

show_route_info() {
    printf "\n"
    line
    printf "${BOLD}${WHITE}Route Information${RESET}\n"
    line

    printf "Target IP      : ${CYAN}%s${RESET}\n" "$TARGET_IP"
    printf "Interface      : ${CYAN}%s${RESET}\n" "$INTERFACE"
    printf "Interface MTU  : ${CYAN}%s${RESET}\n" "$CURRENT_MTU"

    local route
    route="$(ip -4 route get "$TARGET_IP" 2>/dev/null | head -n1)"

    printf "Route          : ${GRAY}%s${RESET}\n" "$route"
}

# ------------------------------------------------------------
# ICMP / MTU testing
# ------------------------------------------------------------

test_mtu_once() {
    local mtu="$1"
    local payload=$(( mtu - 28 ))

    if (( payload <= 0 )); then
        return 1
    fi

    ping \
        -4 \
        -c 1 \
        -W 1 \
        -M do \
        -s "$payload" \
        "$TARGET_IP" \
        >/dev/null 2>&1
}

test_mtu_reliable() {
    local mtu="$1"
    local count="${2:-3}"
    local payload=$(( mtu - 28 ))

    if (( payload <= 0 )); then
        return 1
    fi

    local output

    output="$(
        ping \
            -4 \
            -c "$count" \
            -W 1 \
            -M do \
            -s "$payload" \
            "$TARGET_IP" \
            2>/dev/null
    )"

    local received

    received="$(
        awk -F',' '
        /packets transmitted/ {
            gsub(/[^0-9]/,"",$2)
            print $2
        }' <<< "$output"
    )"

    [[ "$received" == "$count" ]]
}

check_basic_connectivity() {
    info "Checking basic connectivity to ${TARGET_IP}..."

    if ! ping -4 -c 3 -W 2 "$TARGET_IP" >/dev/null 2>&1; then
        error "Destination does not respond to ICMP ping."
        warn "MTU discovery requires ICMP echo replies from the target."
        return 1
    fi

    success "Destination is reachable."
}

find_best_mtu() {
    if [[ -z "$TARGET_IP" ]]; then
        get_target || return 1
    fi

    if ! detect_interface; then
        error "Could not determine the outgoing interface."
        return 1
    fi

    show_route_info

    if ! check_basic_connectivity; then
        return 1
    fi

    printf "\n"

    info "Starting Path MTU discovery..."
    info "Maximum test value: ${CURRENT_MTU}"
    info "Using IPv4 DF packets."
    printf "\n"

    #
    # RFC 791 IPv4 hosts should normally support at least 576 bytes.
    #
    local low=576
    local high="$CURRENT_MTU"
    local best=0

    if ! test_mtu_reliable "$low" 3; then
        error "Even MTU ${low} could not be verified."
        warn "The destination or network may filter large/DF ICMP packets."
        return 1
    fi

    while (( low <= high )); do

        local mid=$(( (low + high) / 2 ))
        local payload=$(( mid - 28 ))

        printf "Testing MTU %-5s (ICMP payload %-5s) ... " "$mid" "$payload"

        if test_mtu_reliable "$mid" 3; then
            printf "${GREEN}PASS${RESET}\n"

            best="$mid"
            low=$(( mid + 1 ))
        else
            printf "${RED}FAIL${RESET}\n"

            high=$(( mid - 1 ))
        fi
    done

    if (( best == 0 )); then
        error "Could not determine a valid MTU."
        return 1
    fi

    printf "\n"
    info "Candidate MTU found: ${best}"
    info "Running final reliability verification..."

    if test_mtu_reliable "$best" 10; then
        success "MTU ${best} passed 10/10 packets."
    else
        warn "MTU ${best} was not fully stable during final verification."

        while (( best > 576 )); do
            best=$(( best - 1 ))

            printf "Retrying MTU %-5s ... " "$best"

            if test_mtu_reliable "$best" 10; then
                printf "${GREEN}PASS${RESET}\n"
                break
            else
                printf "${RED}FAIL${RESET}\n"
            fi
        done
    fi

    BEST_MTU="$best"

    printf "\n"
    line
    printf "${GREEN}${BOLD}Discovery Result${RESET}\n"
    line

    printf "Destination        : ${CYAN}%s${RESET}\n" "$TARGET_IP"
    printf "Interface          : ${CYAN}%s${RESET}\n" "$INTERFACE"
    printf "Current MTU        : ${YELLOW}%s${RESET}\n" "$CURRENT_MTU"
    printf "Discovered MTU     : ${GREEN}${BOLD}%s${RESET}\n" "$BEST_MTU"
    printf "IPv4 TCP MSS       : ${GREEN}%s${RESET}\n" "$(( BEST_MTU - 40 ))"
    printf "ICMP payload       : ${GREEN}%s${RESET}\n" "$(( BEST_MTU - 28 ))"

    printf "\n"

    if (( BEST_MTU < CURRENT_MTU )); then
        warn "The current interface MTU is larger than the discovered Path MTU."
    elif (( BEST_MTU == CURRENT_MTU )); then
        success "The current interface MTU does not exceed the discovered Path MTU."
    fi

    return 0
}

# ------------------------------------------------------------
# Temporary MTU
# ------------------------------------------------------------

apply_temporary_mtu() {
    if [[ -z "$BEST_MTU" ]]; then
        warn "No MTU has been discovered yet."

        if ! get_target; then
            return 1
        fi

        find_best_mtu || return 1
    fi

    detect_interface || {
        error "Could not detect interface."
        return 1
    }

    local old_mtu="$CURRENT_MTU"

    printf "\n"
    info "Applying MTU ${BEST_MTU} temporarily to ${INTERFACE}..."

    if ! ip link set dev "$INTERFACE" mtu "$BEST_MTU"; then
        error "Failed to change interface MTU."
        return 1
    fi

    success "Temporary MTU applied."

    info "Testing destination after MTU change..."

    if test_mtu_reliable "$BEST_MTU" 10; then
        success "Connectivity test passed."
    else
        error "Connectivity verification failed."
        warn "Restoring previous MTU: ${old_mtu}"

        ip link set dev "$INTERFACE" mtu "$old_mtu"

        return 1
    fi

    CURRENT_MTU="$BEST_MTU"

    return 0
}

# ------------------------------------------------------------
# Netplan
# ------------------------------------------------------------

detect_netplan_id() {
    NETPLAN_ID=""

    #
    # First try exact ethernet ID matching interface name.
    #
    if grep -RqsE "^[[:space:]]{4}${INTERFACE}:[[:space:]]*$" "$NETPLAN_DIR"/*.yaml 2>/dev/null; then
        NETPLAN_ID="$INTERFACE"
        return 0
    fi

    #
    # Find an ethernet block whose set-name points to interface.
    #
    local file

    for file in "$NETPLAN_DIR"/*.yaml; do
        [[ -f "$file" ]] || continue

        local result

        result="$(
            awk -v iface="$INTERFACE" '
                /^[[:space:]]{4}[A-Za-z0-9_.:-]+:[[:space:]]*$/ {
                    id=$1
                    sub(/:$/, "", id)
                }

                /^[[:space:]]+set-name:[[:space:]]*/ {
                    name=$2
                    gsub(/["'\'' ]/, "", name)

                    if(name == iface) {
                        print id
                        exit
                    }
                }
            ' "$file"
        )"

        if [[ -n "$result" ]]; then
            NETPLAN_ID="$result"
            return 0
        fi
    done

    return 1
}

backup_netplan() {
    mkdir -p "$BACKUP_DIR"

    local stamp
    stamp="$(date '+%Y%m%d-%H%M%S')"

    local destination="${BACKUP_DIR}/netplan-${stamp}"

    mkdir -p "$destination"

    cp -a "$NETPLAN_DIR"/*.yaml "$destination/" 2>/dev/null || true

    success "Netplan backup created:"
    printf "    ${GRAY}%s${RESET}\n" "$destination"

    printf "%s" "$destination"
}

write_netplan_override() {
    if [[ -z "$BEST_MTU" ]]; then
        error "No discovered MTU available."
        return 1
    fi

    if ! detect_interface; then
        error "Could not detect network interface."
        return 1
    fi

    if ! detect_netplan_id; then
        error "Could not determine Netplan ethernet ID for ${INTERFACE}."
        warn "Automatic persistent configuration has been cancelled."
        return 1
    fi

    info "Netplan interface ID: ${NETPLAN_ID}"

    mkdir -p "$BACKUP_DIR"

    if [[ -f "$OVERRIDE_FILE" ]]; then
        cp -a "$OVERRIDE_FILE" \
            "${BACKUP_DIR}/99-mtu-tuner.yaml.$(date '+%Y%m%d-%H%M%S').bak"
    fi

    cat > "$OVERRIDE_FILE" <<EOF
# ============================================================
# Smart MTU Auto Tuner
# by amirkateb
# Automatically generated
# Target: ${TARGET_IP}
# ============================================================

network:
  version: 2
  ethernets:
    ${NETPLAN_ID}:
      mtu: ${BEST_MTU}
EOF

    success "Created Netplan override:"
    printf "    ${GRAY}%s${RESET}\n" "$OVERRIDE_FILE"

    info "Validating Netplan configuration..."

    if ! netplan generate; then
        error "Netplan validation failed."

        rm -f "$OVERRIDE_FILE"

        error "Override file removed."
        return 1
    fi

    success "Netplan configuration is valid."

    return 0
}

persist_mtu() {
    if [[ -z "$BEST_MTU" ]]; then
        warn "No MTU result is available."

        get_target || return 1
        find_best_mtu || return 1
    fi

    detect_interface || return 1

    #
    # First apply and verify temporarily.
    #
    if [[ "$CURRENT_MTU" != "$BEST_MTU" ]]; then
        if ! apply_temporary_mtu; then
            error "Temporary test failed. Persistent configuration cancelled."
            return 1
        fi
    fi

    printf "\n"
    info "Creating Netplan backup..."

    mkdir -p "$BACKUP_DIR"

    local stamp
    stamp="$(date '+%Y%m%d-%H%M%S')"

    local backup="${BACKUP_DIR}/netplan-${stamp}"

    mkdir -p "$backup"
    cp -a "$NETPLAN_DIR"/*.yaml "$backup/" 2>/dev/null || true

    success "Backup saved to ${backup}"

    if ! write_netplan_override; then
        return 1
    fi

    info "Applying Netplan configuration..."

    if ! netplan apply; then
        error "netplan apply failed."
        warn "The temporary interface MTU may still be active."
        return 1
    fi

    sleep 1

    detect_interface || true

    printf "\n"

    if [[ "$CURRENT_MTU" == "$BEST_MTU" ]]; then
        success "Persistent MTU configuration applied successfully."
    else
        error "Expected MTU ${BEST_MTU}, but interface reports ${CURRENT_MTU}."
        return 1
    fi

    if test_mtu_reliable "$BEST_MTU" 10; then
        success "Post-apply connectivity verification passed."
    else
        warn "MTU was applied, but final destination verification failed."
    fi

    printf "\n"
    line
    printf "${GREEN}${BOLD}Persistent Configuration Complete${RESET}\n"
    line

    printf "Interface       : ${CYAN}%s${RESET}\n" "$INTERFACE"
    printf "Target          : ${CYAN}%s${RESET}\n" "$TARGET_IP"
    printf "Configured MTU  : ${GREEN}${BOLD}%s${RESET}\n" "$BEST_MTU"
    printf "TCP MSS         : ${GREEN}%s${RESET}\n" "$(( BEST_MTU - 40 ))"
    printf "Netplan file    : ${GRAY}%s${RESET}\n" "$OVERRIDE_FILE"
    printf "Backup          : ${GRAY}%s${RESET}\n" "$backup"
}

# ------------------------------------------------------------
# Full automatic mode
# ------------------------------------------------------------

full_auto() {
    header

    printf "${MAGENTA}${BOLD}FULL AUTOMATIC MTU OPTIMIZATION${RESET}\n\n"

    get_target || {
        pause
        return
    }

    printf "\n"

    if ! find_best_mtu; then
        pause
        return
    fi

    printf "\n"

    if [[ "$BEST_MTU" == "$CURRENT_MTU" ]]; then
        success "The interface already uses the discovered MTU."
    else
        printf "${WHITE}Apply MTU ${GREEN}%s${WHITE} to ${CYAN}%s${WHITE}? [y/N]: ${RESET}" \
            "$BEST_MTU" "$INTERFACE"

        read -r answer

        if [[ ! "$answer" =~ ^[Yy]$ ]]; then
            warn "Operation cancelled."
            pause
            return
        fi

        if ! apply_temporary_mtu; then
            pause
            return
        fi
    fi

    printf "\n"
    printf "${WHITE}Make MTU ${GREEN}%s${WHITE} persistent using Netplan? [y/N]: ${RESET}" \
        "$BEST_MTU"

    read -r answer

    if [[ "$answer" =~ ^[Yy]$ ]]; then
        persist_mtu
    else
        warn "Persistent configuration skipped."
        info "The current MTU change will be lost after reboot."
    fi

    pause
}

# ------------------------------------------------------------
# Status
# ------------------------------------------------------------

show_status() {
    header

    printf "${MAGENTA}${BOLD}SYSTEM MTU STATUS${RESET}\n\n"

    printf "${BOLD}${WHITE}Interfaces${RESET}\n"
    line

    ip -br link | while read -r row; do
        printf "${GRAY}%s${RESET}\n" "$row"
    done

    printf "\n${BOLD}${WHITE}IPv4 Routes${RESET}\n"
    line

    ip -4 route

    printf "\n${BOLD}${WHITE}MTU Netplan Override${RESET}\n"
    line

    if [[ -f "$OVERRIDE_FILE" ]]; then
        cat "$OVERRIDE_FILE"
    else
        warn "No MTU tuner override is currently installed."
    fi

    printf "\n${BOLD}${WHITE}Original Netplan Files${RESET}\n"
    line

    local file

    for file in "$NETPLAN_DIR"/*.yaml; do
        [[ -f "$file" ]] || continue

        printf "\n${CYAN}%s${RESET}\n" "$file"
        grep -E '^[[:space:]]*(mtu:|set-name:|addresses:|match:|[A-Za-z0-9_.:-]+:)' "$file" || true
    done

    pause
}

# ------------------------------------------------------------
# Restore
# ------------------------------------------------------------

restore_configuration() {
    header

    printf "${MAGENTA}${BOLD}RESTORE MTU CONFIGURATION${RESET}\n\n"

    if [[ ! -f "$OVERRIDE_FILE" ]]; then
        warn "No active MTU override file exists."
        pause
        return
    fi

    printf "${WHITE}Current override:${RESET}\n\n"
    cat "$OVERRIDE_FILE"

    printf "\n"
    warn "This will remove the MTU override created by this script."

    printf "${WHITE}Continue? [y/N]: ${RESET}"
    read -r answer

    if [[ ! "$answer" =~ ^[Yy]$ ]]; then
        warn "Restore cancelled."
        pause
        return
    fi

    mkdir -p "$BACKUP_DIR"

    cp -a "$OVERRIDE_FILE" \
        "${BACKUP_DIR}/removed-99-mtu-tuner.$(date '+%Y%m%d-%H%M%S').yaml"

    rm -f "$OVERRIDE_FILE"

    if ! netplan generate; then
        error "Netplan configuration is invalid after removing override."
        pause
        return
    fi

    info "Applying original Netplan configuration..."

    if netplan apply; then
        success "MTU override removed."
        success "Original Netplan MTU configuration restored."
    else
        error "Failed to apply Netplan."
    fi

    pause
}

# ------------------------------------------------------------
# Manual target test
# ------------------------------------------------------------

manual_discovery() {
    header

    printf "${MAGENTA}${BOLD}PATH MTU DISCOVERY${RESET}\n\n"

    TARGET_IP=""
    BEST_MTU=""

    get_target || {
        pause
        return
    }

    find_best_mtu

    pause
}

temporary_mode() {
    header

    printf "${MAGENTA}${BOLD}TEMPORARY MTU OPTIMIZATION${RESET}\n\n"

    TARGET_IP=""
    BEST_MTU=""

    get_target || {
        pause
        return
    }

    find_best_mtu || {
        pause
        return
    }

    printf "\n"

    printf "${WHITE}Apply discovered MTU ${GREEN}%s${WHITE} temporarily? [y/N]: ${RESET}" \
        "$BEST_MTU"

    read -r answer

    if [[ "$answer" =~ ^[Yy]$ ]]; then
        apply_temporary_mtu
    else
        warn "Operation cancelled."
    fi

    pause
}

# ------------------------------------------------------------
# Diagnostics
# ------------------------------------------------------------

diagnostics() {
    header

    printf "${MAGENTA}${BOLD}NETWORK DIAGNOSTICS${RESET}\n\n"

    get_target || {
        pause
        return
    }

    if ! detect_interface; then
        error "Unable to detect interface."
        pause
        return
    fi

    show_route_info

    printf "\n"
    line
    printf "${BOLD}${WHITE}Standard Ping${RESET}\n"
    line

    ping -4 -c 5 "$TARGET_IP" || true

    printf "\n"
    line
    printf "${BOLD}${WHITE}MTU Probe Summary${RESET}\n"
    line

    local mtu

    for mtu in \
        "$CURRENT_MTU" \
        $(( CURRENT_MTU - 2 )) \
        $(( CURRENT_MTU - 4 )) \
        $(( CURRENT_MTU - 8 )) \
        $(( CURRENT_MTU - 16 )) \
        1400 \
        1396 \
        1380 \
        1360
    do
        if (( mtu < 576 )); then
            continue
        fi

        printf "MTU %-5s : " "$mtu"

        if test_mtu_reliable "$mtu" 3; then
            printf "${GREEN}PASS${RESET}\n"
        else
            printf "${RED}FAIL${RESET}\n"
        fi
    done

    pause
}

# ------------------------------------------------------------
# Menu
# ------------------------------------------------------------

main_menu() {
    while true; do
        header

        printf "${BOLD}${WHITE}Select an option:${RESET}\n\n"

        printf "  ${CYAN}[1]${RESET}  Full Automatic Optimization\n"
        printf "  ${CYAN}[2]${RESET}  Find Best Path MTU\n"
        printf "  ${CYAN}[3]${RESET}  Apply Temporary MTU\n"
        printf "  ${CYAN}[4]${RESET}  Show Current MTU Status\n"
        printf "  ${CYAN}[5]${RESET}  Network Diagnostics\n"
        printf "  ${CYAN}[6]${RESET}  Restore Original Configuration\n"
        printf "\n"
        printf "  ${RED}[0]${RESET}  Exit\n"

        printf "\n"
        line
        printf "${WHITE}Choice: ${RESET}"

        read -r choice

        case "$choice" in
            1)
                full_auto
                ;;
            2)
                manual_discovery
                ;;
            3)
                temporary_mode
                ;;
            4)
                show_status
                ;;
            5)
                diagnostics
                ;;
            6)
                restore_configuration
                ;;
            0)
                printf "\n${GREEN}Goodbye.${RESET}\n\n"
                exit 0
                ;;
            *)
                error "Invalid option."
                sleep 1
                ;;
        esac
    done
}

# ------------------------------------------------------------
# Startup
# ------------------------------------------------------------

require_root
check_dependencies
mkdir -p "$BACKUP_DIR"

main_menu
