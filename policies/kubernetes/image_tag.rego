package main

import rego.v1

# METADATA
# title: Images must be pinned
# description: Reject the latest tag and untagged images. Digest-pinned images are accepted because they are immutable.
# custom:
#   severity: high
#   category: supply-chain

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

all_containers := array.concat(containers, init_containers)

deny contains msg if {
	input.kind in workload_kinds
	some container in all_containers
	image := container.image
	not contains(image, "@sha256:")
	parts := split(image, "/")
	last := parts[count(parts) - 1]
	not contains(last, ":")
	msg := sprintf("%s/%s: container %q image %q has no tag", [input.kind, input.metadata.name, container.name, image])
}

deny contains msg if {
	input.kind in workload_kinds
	some container in all_containers
	image := container.image
	not contains(image, "@sha256:")
	endswith(image, ":latest")
	msg := sprintf("%s/%s: container %q uses the mutable latest tag", [input.kind, input.metadata.name, container.name])
}
