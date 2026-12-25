#!/bin/sh
for command; do :; done
if [ "$command" = spec ]; then
  echo '{"protocol_version":1,"name":"test-shell","version":"1.0.0","node_types":[{"type":"source_test_shell","kind":"source","display_name":"Test"}]}'
fi
