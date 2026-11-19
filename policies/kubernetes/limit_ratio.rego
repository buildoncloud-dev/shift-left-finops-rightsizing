package main

import rego.v1

# METADATA
# title: Limit must not exceed 2x request
# description: A limit greater than twice the request hides over-provisioning and lets a single workload claim a large burst budget.
# custom:
#   severity: medium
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

# CPU is normalized to millicores.
parse_cpu(q) := q * 1000 if is_number(q)

parse_cpu(q) := v if {
	is_string(q)
	endswith(q, "m")
	v := to_number(trim_suffix(q, "m"))
}

parse_cpu(q) := v if {
	is_string(q)
	not endswith(q, "m")
	v := to_number(q) * 1000
}

# Memory is normalized to bytes.
parse_memory(q) := q if is_number(q)
parse_memory(q) := units.parse_bytes(q) if is_string(q)

check_cpu_ratio(container) := msg if {
	cpu_request := parse_cpu(container.resources.requests.cpu)
	cpu_limit := parse_cpu(container.resources.limits.cpu)
	cpu_limit > cpu_request * 2
	msg := sprintf("container %q CPU limit %s is more than 2x request %s", [container.name, container.resources.limits.cpu, container.resources.requests.cpu])
}

check_memory_ratio(container) := msg if {
	memory_request := parse_memory(container.resources.requests.memory)
	memory_limit := parse_memory(container.resources.limits.memory)
	memory_limit > memory_request * 2
	msg := sprintf("container %q memory limit %s is more than 2x request %s", [container.name, container.resources.limits.memory, container.resources.requests.memory])
}

deny contains msg if {
	input.kind in workload_kinds
	some container in containers
	msg := check_cpu_ratio(container)
}

deny contains msg if {
	input.kind in workload_kinds
	some container in init_containers
	msg := check_cpu_ratio(container)
}

deny contains msg if {
	input.kind in workload_kinds
	some container in containers
	msg := check_memory_ratio(container)
}

deny contains msg if {
	input.kind in workload_kinds
	some container in init_containers
	msg := check_memory_ratio(container)
}
