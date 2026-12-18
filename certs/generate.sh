#!/bin/sh
set -e

CERT_DIR="${CERT_DIR:-/certs}"
mkdir -p "$CERT_DIR"

if [ -f "$CERT_DIR/ca.crt" ] && [ -f "$CERT_DIR/server.crt" ] && [ -f "$CERT_DIR/server.key" ]; then
    echo "TLS certificates already exist in $CERT_DIR, skipping generation."
    exit 0
fi

echo "Generating self-signed CA and MQTT broker TLS certificates in $CERT_DIR..."
openssl req -new -x509 -days 365 -nodes \
    -keyout "$CERT_DIR/ca.key" \
    -out "$CERT_DIR/ca.crt" \
    -sha256 \
    -subj "/C=UA/O=IoT-MC2-Kononenko/CN=House-Security-Root-CA"

openssl genrsa -out "$CERT_DIR/server.key" 2048

cat > "$CERT_DIR/server_ext.cnf" <<EOF
[req]
default_bits = 2048
prompt = no
default_md = sha256
distinguished_name = dn
req_extensions = v3_req

[dn]
C = UA
O = IoT-MC2-Kononenko
CN = mqtt_broker

[v3_req]
subjectAltName = @alt_names

[alt_names]
DNS.1 = mqtt_broker
DNS.2 = localhost
IP.1 = 127.0.0.1
EOF

openssl req -new -key "$CERT_DIR/server.key" -out "$CERT_DIR/server.csr" -config "$CERT_DIR/server_ext.cnf"
openssl x509 -req -in "$CERT_DIR/server.csr" -CA "$CERT_DIR/ca.crt" -CAkey "$CERT_DIR/ca.key" -CAcreateserial \
    -out "$CERT_DIR/server.crt" -days 365 -sha256 -extensions v3_req -extfile "$CERT_DIR/server_ext.cnf"

chmod 644 "$CERT_DIR/ca.crt" "$CERT_DIR/server.crt" "$CERT_DIR/server.key" || true
echo "TLS certificates generated successfully."
