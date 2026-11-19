package main

import rego.v1

# METADATA
# title: Resource requests and limits are required
# description: Every workload container must declare CPU and memory requests and limits so that scheduling and cost can be reasoned about.
# custom:
#   severity: high
#   category: right-sizing

workload_kinds := {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}

pod_spec := spec if {
	input.kind in workload_kinds
	input.kind != "CronJob"
	spec := input.spec.template.spec
}

pod_spec := spec if {
	input.kind == "CronJob"
	spec := input.spec.jobTemplate.spec.template.spec
}

containers := object.get(pod_spec, "containers", [])
init_containers := object.get(pod_spec, "initContainers", [])

required_fields := [
	["requests", "cpu"],
	["requests", "memory"],
	["limits", "cpu"],
	["limits", "memory"],
]

deny contains msg if {
	input.kind in workload_kinds
	some container in containers
	some field in required_fields
	section := field[0]
	resource := field[1]
	not container.resources[section][resource]
	msg := sprintf("%s/%s: container %q is missing resources.%s.%s", [input.kind, input.metadata.name, container.name, section, resource])
}

deny contains msg if {
	input.kind in workload_kinds
	some container in init_containers
	some field in required_fields
	section := field[0]
	resource := field[1]
	not container.resources[section][resource]
	msg := sprintf("%s/%s: initContainer %q is missing resources.%s.%s", [input.kind, input.metadata.name, container.name, section, resource])
}
