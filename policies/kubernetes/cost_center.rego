package main

import rego.v1

# METADATA
# title: Required cost-center label
# description: Every workload must carry a cost-center label in the form cc-<lowercase-name> so spend can be allocated.
# custom:
#   severity: high
#   category: allocation

workload_kinds := {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}

deny contains msg if {
	input.kind in workload_kinds
	labels := object.get(input.metadata, "labels", {})
	cost_center := object.get(labels, "cost-center", "")
	not regex.match("^cc-[a-z0-9-]+$", cost_center)
	msg := sprintf("%s/%s: missing or invalid cost-center label (got %q, want cc-<lowercase-name>)", [input.kind, input.metadata.name, cost_center])
}
