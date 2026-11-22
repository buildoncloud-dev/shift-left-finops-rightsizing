package main

import rego.v1

# METADATA
# title: Monthly cost budget
# description: Fails a pull request when the InfraCost diff increases monthly spend above the budget or the resulting total exceeds the ceiling.
# custom:
#   severity: high
#   category: cost-policy

deny contains msg if {
	delta := to_number(input.diffTotalMonthlyCost)
	budget := to_number(data.budget.maxMonthlyIncreaseUsd)
	delta > budget
	msg := sprintf("monthly cost increase $%.2f exceeds the allowed budget of $%v", [delta, budget])
}

deny contains msg if {
	total := to_number(input.totalMonthlyCost)
	ceiling := to_number(data.budget.maxTotalMonthlyCostUsd)
	total > ceiling
	msg := sprintf("resulting monthly cost $%.2f exceeds the ceiling of $%v", [total, ceiling])
}
