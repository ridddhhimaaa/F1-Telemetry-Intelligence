"""
Validation and data splitting governance for F1 Telemetry Machine Learning.
Enforces grouped cross-validation (GroupKFold, LeaveOneGroupOut) to prevent
spatial, temporal, and driver identity leakage.
"""

from typing import Generator, Tuple, List, Optional
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut


class GroupedTelemetrySplitter:
    """
    Enforces that telemetry rows belonging to the same lap or same driver are never
    split across training and validation sets simultaneously.
    """

    def __init__(self, group_col: str = "Driver", n_splits: int = 5, random_state: int = 42):
        self.group_col = group_col
        self.n_splits = n_splits
        self.random_state = random_state

    def split(
        self, df: pd.DataFrame
    ) -> Generator[Tuple[np.ndarray, np.ndarray], None, None]:
        """
        Yields train_idx, val_idx guaranteeing that distinct groups do not overlap.
        """
        if self.group_col not in df.columns:
            raise ValueError(f"Group column '{self.group_col}' not found in DataFrame.")

        groups = df[self.group_col].values
        unique_groups = len(np.unique(groups))
        actual_splits = min(self.n_splits, unique_groups)

        gkf = GroupKFold(n_splits=actual_splits)
        indices = np.arange(len(df))

        for train_idx, val_idx in gkf.split(indices, groups=groups):
            yield train_idx, val_idx

    def get_holdout_split(
        self, df: pd.DataFrame, test_group_ratio: float = 0.2
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Partitions DataFrame into train and holdout sets by selecting holdout groups.
        """
        if self.group_col not in df.columns:
            raise ValueError(f"Group column '{self.group_col}' not found in DataFrame.")

        unique_groups = df[self.group_col].unique()
        rng = np.random.RandomState(self.random_state)
        shuffled_groups = rng.permutation(unique_groups)

        n_test_groups = max(1, int(len(unique_groups) * test_group_ratio))
        test_groups = set(shuffled_groups[:n_test_groups])
        train_groups = set(shuffled_groups[n_test_groups:])

        train_df = df[df[self.group_col].isin(train_groups)].copy()
        test_df = df[df[self.group_col].isin(test_groups)].copy()

        return train_df, test_df


def verify_split_isolation(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    group_col: str = "Driver"
) -> bool:
    """
    Asserts zero overlap of groups between train and test splits.
    """
    train_groups = set(train_df[group_col].unique())
    test_groups = set(test_df[group_col].unique())
    overlap = train_groups.intersection(test_groups)

    if len(overlap) > 0:
        raise AssertionError(
            f"Data leakage detected! Shared groups in train and test: {overlap}"
        )
    return True
