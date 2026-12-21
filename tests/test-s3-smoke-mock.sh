#!/usr/bin/env bash
exec bash "$(dirname -- "$0")/s3-smoke-test-mock.sh" "$@"