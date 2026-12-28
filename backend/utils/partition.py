"""
This module contains a function that partitions people into groups, 
according to compatibility constraints.

The function uses the Google OR-Tools CP-SAT solver to find a solution 
that satisfies the constraints.
"""

from time import monotonic
from typing import List, Tuple
from ortools.sat.python import cp_model


# Total time allowed to the solver, below the 30-second timeout of the frontend
MAX_SOLVER_SECONDS = 20.0


def _merge_compatible(
        person_names: List[str],
        compatible_pairs: List[Tuple[str, str]]
) -> List[List[str]]:
    """
    Merges the people who must sit together, directly or through others, into blocks.
    """
    block_of = {person: [person] for person in person_names}
    for person1, person2 in compatible_pairs:
        block1, block2 = block_of[person1], block_of[person2]
        if block1 is not block2:
            block1.extend(block2)
            for person in block2:
                block_of[person] = block1
    return list({id(block): block for block in block_of.values()}.values())


def _first_fit(
        blocks: List[List[str]],
        incompatible_pairs: List[Tuple[str, str]],
        capacity: int
) -> List[List[str]]:
    """
    Builds a valid partition by putting each block, largest first, into the first
    group that accepts it. It may use more groups than necessary.
    """
    conflicts = set(incompatible_pairs) | {(b, a) for a, b in incompatible_pairs}
    groups = []
    for block in sorted(blocks, key=len, reverse=True):
        for group in groups:
            if len(group) + len(block) <= capacity and not any(
                    (a, b) in conflicts for a in group for b in block):
                group.extend(block)
                break
        else:
            groups.append(list(block))
    return groups


def partition_people(
        person_names: List[str],
        compatible_pairs: List[Tuple[str, str]],
        incompatible_pairs: List[Tuple[str, str]],
        capacity: int
) -> List[List[str]]:
    """
    Partitions people into groups according to compatibility constraints.
    Parameters:
    -----------
    person_names : List[str]
        The names of people to partition.
    compatible_pairs : List[Tuple[str, str]]
        Pairs of people who should be in the same group.
    incompatible_pairs : List[Tuple[str, str]]
        Pairs of people who should not be in the same group.
    capacity : int
        The maximum number of people in each group.
   
    Returns:
    --------
    List[List[str]]
        A list of groups of people that satisfy the constraints
        or an empty list if the constraints are contradictory.

    Raises:
    -------
    ValueError
        If the capacity is lower than 1.

    The smallest possible number of groups is tried first, then one more each time.
    If the solver runs out of time, a valid partition is still returned, but it may
    use more groups than necessary.
    """
    if capacity < 1:
        raise ValueError("The capacity must be at least 1.")

    # No number of groups can help if a block is too large or contains a conflict
    blocks = _merge_compatible(person_names, compatible_pairs)
    if any(len(block) > capacity for block in blocks):
        return []
    if any(person1 in block and person2 in block
           for person1, person2 in incompatible_pairs for block in blocks):
        return []

    fallback = _first_fit(blocks, incompatible_pairs, capacity)
    min_groups = -(-len(person_names) // capacity)
    deadline = monotonic() + MAX_SOLVER_SECONDS
    for num_groups in range(min_groups, len(fallback) + 1):
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        groups = _solve_partition(
            person_names, compatible_pairs, incompatible_pairs,
            capacity, num_groups, remaining)
        if groups:
            return groups
    return fallback


def _solve_partition(
        person_names: List[str],
        compatible_pairs: List[Tuple[str, str]],
        incompatible_pairs: List[Tuple[str, str]],
        capacity: int,
        num_groups: int,
        max_seconds: float
) -> List[List[str]]:
    """
    Looks for a partition into exactly num_groups groups with the CP-SAT solver.
    Returns an empty list if none is found within max_seconds.
    """
    # Create a CP-SAT model
    model = cp_model.CpModel()
    num_people = len(person_names)

    # Create a variable for each person representing the group they belong to
    people = [model.NewIntVar(
        0, num_groups - 1, f"person_{i}") for i in range(num_people)]

    # Add constraints for compatible pairs
    for person1, person2 in compatible_pairs:
        model.Add(people[person_names.index(person1)] ==
                  people[person_names.index(person2)])

    # Add constraints for incompatible pairs
    for person1, person2 in incompatible_pairs:
        model.Add(people[person_names.index(person1)] !=
                  people[person_names.index(person2)])

    # Indicator variables for group membership and enforce group sizes
    is_in_group = [[model.NewBoolVar(f"is_{person}_in_group_{group}") \
         for group in range(num_groups)] for person in person_names]

    # Each person must be in exactly one group
    for i, person in enumerate(person_names):
        model.Add(sum(is_in_group[i]) == 1)
        # Link the indicator variables to the people variables
        for group in range(num_groups):
            model.Add(people[i] == group).OnlyEnforceIf(is_in_group[i][group])
            model.Add(people[i] != group).OnlyEnforceIf(
                is_in_group[i][group].Not())

    # Each group must have at least one person and not exceed capacity
    for group in range(num_groups):
        group_members = [is_in_group[i][group] for i in range(num_people)]
        model.Add(sum(group_members) >= 1)
        model.Add(sum(group_members) <= capacity)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_seconds
    status = solver.Solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        groups = [[] for _ in range(num_groups)]
        for i, person in enumerate(person_names):
            assigned_group = solver.Value(people[i])
            groups[assigned_group].append(person)
        # Remove any empty groups
        return [group for group in groups if group]
    else:
        return []
