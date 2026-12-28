"""
Test suite for the partition_people function in the partition module.

To run this test suite, run the following command from the project root:
```
python -m unittest tests.test_partition
```
"""


import unittest
from unittest import mock

from backend.utils.partition import partition_people


class TestPartitionPeople(unittest.TestCase):
    """
    Test suite for the partition_people function.
    """

    def test_no_constraints(self):
        """
        Test partitioning with no compatibility or incompatibility constraints.
        """
        person_names = ["Alice", "Bob", "Charlie", "David"]
        compatible_pairs = []
        incompatible_pairs = []
        capacity = 2
        groups = partition_people(
            person_names, compatible_pairs, incompatible_pairs, capacity)

        # Check that all persons appear in some group.
        grouped_persons = [person for group in groups for person in group]
        self.assertCountEqual(grouped_persons, person_names)

        # Check that no group exceeds the capacity.
        for group in groups:
            self.assertLessEqual(len(group), capacity)

    def test_compatible_pairs(self):
        """Test that people required to be together end up in the same group."""
        person_names = ["Alice", "Bob", "Charlie", "David"]
        compatible_pairs = [("Alice", "Bob")]
        incompatible_pairs = []
        capacity = 3
        groups = partition_people(
            person_names, compatible_pairs, incompatible_pairs, capacity)

        # Find the groups for Alice and Bob.
        group_alice = group_bob = None
        for group in groups:
            if "Alice" in group:
                group_alice = group
            if "Bob" in group:
                group_bob = group

        self.assertIsNotNone(group_alice)
        self.assertIsNotNone(group_bob)
        self.assertEqual(group_alice, group_bob,
                         "Alice and Bob should be in the same group.")

    def test_incompatible_pairs(self):
        """
        Test that people required to be separate end up in different groups.
        """
        person_names = ["Alice", "Bob", "Charlie", "David"]
        compatible_pairs = []
        incompatible_pairs = [("Alice", "Bob")]
        capacity = 3
        groups = partition_people(
            person_names, compatible_pairs, incompatible_pairs, capacity)

        # Find the groups for Alice and Bob.
        group_alice = group_bob = None
        for group in groups:
            if "Alice" in group:
                group_alice = group
            if "Bob" in group:
                group_bob = group

        self.assertIsNotNone(group_alice)
        self.assertIsNotNone(group_bob)
        self.assertNotEqual(group_alice, group_bob,
                            "Alice and Bob should not be in the same group.")

    def test_unsolvable_constraints(self):
        """
        Test that contradictory constraints (being forced to be together and apart)
        result in no solution.
        """
        person_names = ["Alice", "Bob"]
        compatible_pairs = [("Alice", "Bob")]
        incompatible_pairs = [("Alice", "Bob")]
        capacity = 2
        groups = partition_people(
            person_names, compatible_pairs, incompatible_pairs, capacity)
        self.assertEqual(
            groups, [], "Expected no solution due to contradictory constraints.")

    def test_all_in_one_group(self):
        """
        Test that when the capacity is larger than the number of people,
        all people are grouped together.
        """
        person_names = ["Alice", "Bob", "Charlie"]
        compatible_pairs = []
        incompatible_pairs = []
        capacity = 5  # More than the number of persons.
        groups = partition_people(
            person_names, compatible_pairs, incompatible_pairs, capacity)
        self.assertEqual(
            len(groups), 1, "All people should be in a single group.")
        self.assertCountEqual(groups[0], person_names)

    def test_more_groups_than_minimum(self):
        """
        Test that an extra group is used when the minimum number is not enough.
        """
        person_names = ["Alice", "Bob", "Charlie", "David"]
        groups = partition_people(person_names, [], [("Alice", "Bob")], 4)
        self.assertEqual(len(groups), 2)
        self.assertCountEqual(
            [person for group in groups for person in group], person_names)
        self.assertFalse(any({"Alice", "Bob"} <= set(group) for group in groups))

    def test_block_larger_than_capacity(self):
        """
        Test that chained compatible pairs exceeding the capacity have no solution.
        """
        groups = partition_people(
            ["Alice", "Bob", "Charlie"], [("Alice", "Bob"), ("Bob", "Charlie")], [], 2)
        self.assertEqual(groups, [])

    def test_solver_out_of_time(self):
        """
        Test that a valid partition is returned when the solver has no time left.
        """
        person_names = ["Alice", "Bob", "Charlie", "David", "Eve"]
        with mock.patch("backend.utils.partition.MAX_SOLVER_SECONDS", 0):
            groups = partition_people(
                person_names, [("Alice", "Bob")], [("Bob", "Charlie")], 3)
        self.assertCountEqual(
            [person for group in groups for person in group], person_names)
        self.assertTrue(all(len(group) <= 3 for group in groups))
        self.assertTrue(any({"Alice", "Bob"} <= set(group) for group in groups))
        self.assertFalse(any({"Bob", "Charlie"} <= set(group) for group in groups))

    def test_invalid_capacity(self):
        """
        Test that a capacity lower than 1 is refused.
        """
        with self.assertRaises(ValueError):
            partition_people(["Alice"], [], [], 0)


if __name__ == '__main__':
    unittest.main()
