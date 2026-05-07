FROM n8nio/n8n:latest

USER root

# Install Python3 and pip
RUN apk add --no-cache python3 py3-pip

USER node
