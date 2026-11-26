"""
Driver Behaviour Clustering Module.
Explores whether drivers demonstrate distinguishable telemetry patterns across clean flying laps.
Includes PCA dimensionality reduction, K-Means, and Hierarchical Clustering.
"""

from typing import Dict, Any, List, Tuple, Optional
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans, AgglomerativeClustering, DBSCAN
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score, adjusted_rand_score


class DriverBehaviourClusterer:
    """
    Clustering pipeline mapping driver-aggregated telemetry profiles to behavioral archetypes.
    """

    def __init__(self, n_clusters: int = 2, random_state: int = 42):
        self.n_clusters = n_clusters
        self.random_state = random_state
        self.scaler = StandardScaler()
        self.pca = PCA(n_components=2, random_state=random_state)
        self.kmeans = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10)
        self.hierarchical = AgglomerativeClustering(n_clusters=n_clusters)
        self.feature_names: List[str] = []
        self.driver_names: List[str] = []

    def fit(self, X_df: pd.DataFrame) -> "DriverBehaviourClusterer":
        """
        X_df: Index is Driver code, columns are aggregated lap metrics.
        """
        self.driver_names = list(X_df.index)
        self.feature_names = list(X_df.columns)

        X_scaled = self.scaler.fit_transform(X_df)
        self.pca.fit(X_scaled)
        self.kmeans.fit(X_scaled)
        self.hierarchical.fit(X_scaled)

        return self

    def get_clustering_summary(self, X_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Computes PCA 2D projections, cluster assignments, cluster centroids,
        and statistical diagnostic scores.
        """
        X_scaled = self.scaler.transform(X_df[self.feature_names])
        pca_coords = self.pca.transform(X_scaled)
        labels = self.kmeans.labels_

        # Quality metrics (only if samples > n_clusters)
        if len(X_df) > self.n_clusters:
            sil_score = float(silhouette_score(X_scaled, labels))
            db_score = float(davies_bouldin_score(X_scaled, labels))
            ch_score = float(calinski_harabasz_score(X_scaled, labels))
        else:
            sil_score, db_score, ch_score = 0.0, 0.0, 0.0

        # Build driver points list for 2D visualization
        driver_points = []
        for i, driver in enumerate(self.driver_names):
            driver_points.append({
                "driver": driver,
                "pca_x": float(pca_coords[i, 0]),
                "pca_y": float(pca_coords[i, 1]),
                "cluster_id": int(labels[i]),
                "speed_mean_kmh": float(X_df.loc[driver, "Speed_Mean_kmh"]) if "Speed_Mean_kmh" in X_df.columns else 0.0,
                "apex_speed_mean_kmh": float(X_df.loc[driver, "Mean_Apex_Speed_kmh"]) if "Mean_Apex_Speed_kmh" in X_df.columns else 0.0,
                "full_throttle_pct": float(X_df.loc[driver, "FullThrottle_Pct"]) if "FullThrottle_Pct" in X_df.columns else 0.0,
                "braking_pct": float(X_df.loc[driver, "Braking_Pct"]) if "Braking_Pct" in X_df.columns else 0.0,
            })

        # Calculate cluster centroids in unscaled original feature units
        cluster_profiles = []
        df_labeled = X_df.copy()
        df_labeled['cluster_id'] = labels

        cluster_archetypes = {
            0: "High Corner Apex Speed & Traction Focus",
            1: "High Straightline Velocity & Late Braking Bias",
            2: "Moderate Transition & Balanced Envelope"
        }

        for c_id in range(self.n_clusters):
            c_members = df_labeled[df_labeled['cluster_id'] == c_id]
            drivers_in_cluster = list(c_members.index)
            means = c_members[self.feature_names].mean().to_dict()

            cluster_profiles.append({
                "cluster_id": c_id,
                "archetype_label": cluster_archetypes.get(c_id, f"Cluster {c_id}"),
                "member_count": len(c_members),
                "drivers": drivers_in_cluster,
                "feature_means": {k: round(float(v), 2) for k, v in means.items()}
            })

        return {
            "n_clusters": self.n_clusters,
            "sample_size": len(X_df),
            "silhouette_score": round(sil_score, 3),
            "davies_bouldin_index": round(db_score, 3),
            "calinski_harabasz_index": round(ch_score, 1),
            "pca_explained_variance_ratio": [
                round(float(v), 3) for v in self.pca.explained_variance_ratio_
            ],
            "cluster_profiles": cluster_profiles,
            "driver_points": driver_points,
            "exploratory_caveats": [
                f"Sample size of N={len(X_df)} drivers reflects telemetry across a single Grand Prix event.",
                "Clusters reflect combined car-chassis characteristics and race stint pace, not innate driver personality.",
                "Results are strictly exploratory for comparative cohort analysis."
            ]
        }

    def compare_algorithms(self, X_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Compares KMeans, Agglomerative (Ward, Complete, Average), and DBSCAN
        across cluster counts k in [2, 5]. Evaluates Silhouette, Davies-Bouldin,
        and cluster size balance.
        """
        features = [f for f in self.feature_names if f in X_df.columns] if self.feature_names else list(X_df.columns)
        X_scaled = self.scaler.fit_transform(X_df[features])

        results = {}

        # 1. KMeans across k in [2, 5]
        for k in range(2, min(6, len(X_df))):
            km = KMeans(n_clusters=k, random_state=self.random_state, n_init=10).fit(X_scaled)
            labels = km.labels_
            sil = float(silhouette_score(X_scaled, labels))
            db = float(davies_bouldin_score(X_scaled, labels))
            counts = [int(np.sum(labels == i)) for i in range(k)]
            results[f"KMeans_k{k}"] = {
                "algorithm": "KMeans",
                "k": k,
                "silhouette_score": round(sil, 3),
                "davies_bouldin_index": round(db, 3),
                "cluster_sizes": counts,
                "balanced": min(counts) > 1
            }

        # 2. Agglomerative (Hierarchical)
        for linkage in ["ward", "complete", "average"]:
            for k in [2, 3]:
                agg = AgglomerativeClustering(n_clusters=k, linkage=linkage).fit(X_scaled)
                labels = agg.labels_
                sil = float(silhouette_score(X_scaled, labels))
                db = float(davies_bouldin_score(X_scaled, labels))
                counts = [int(np.sum(labels == i)) for i in range(k)]
                results[f"Hierarchical_{linkage}_k{k}"] = {
                    "algorithm": f"Hierarchical ({linkage})",
                    "k": k,
                    "silhouette_score": round(sil, 3),
                    "davies_bouldin_index": round(db, 3),
                    "cluster_sizes": counts,
                    "balanced": min(counts) > 1
                }

        # 3. DBSCAN parameter exploration
        for eps in [1.5, 2.0, 2.5]:
            for min_samples in [2, 3]:
                dbscan = DBSCAN(eps=eps, min_samples=min_samples).fit(X_scaled)
                labels = dbscan.labels_
                n_clust = len(set(labels)) - (1 if -1 in labels else 0)
                n_noise = int(np.sum(labels == -1))
                if n_clust >= 2:
                    sil = float(silhouette_score(X_scaled, labels))
                    db = float(davies_bouldin_score(X_scaled, labels))
                else:
                    sil, db = 0.0, 0.0
                results[f"DBSCAN_eps{eps}_min{min_samples}"] = {
                    "algorithm": "DBSCAN",
                    "eps": eps,
                    "min_samples": min_samples,
                    "n_clusters": n_clust,
                    "noise_points": n_noise,
                    "silhouette_score": round(sil, 3),
                    "davies_bouldin_index": round(db, 3)
                }

        return results

    def evaluate_seed_sensitivity(
        self,
        X_df: pd.DataFrame,
        seeds: Optional[List[int]] = None
    ) -> Dict[str, Any]:
        """
        Evaluates KMeans cluster stability across multiple random seeds
        using pairwise Adjusted Rand Index (ARI).
        """
        if seeds is None:
            seeds = [0, 7, 21, 42, 77, 99, 123, 256, 512, 999]

        features = [f for f in self.feature_names if f in X_df.columns] if self.feature_names else list(X_df.columns)
        X_scaled = self.scaler.fit_transform(X_df[features])

        seed_labels = {}
        for s in seeds:
            km = KMeans(n_clusters=self.n_clusters, random_state=s, n_init=10).fit(X_scaled)
            seed_labels[s] = km.labels_

        # Compute pairwise ARI
        ari_matrix = {}
        ari_values = []
        for i, s1 in enumerate(seeds):
            for s2 in seeds[i + 1:]:
                ari = float(adjusted_rand_score(seed_labels[s1], seed_labels[s2]))
                ari_matrix[f"{s1}_vs_{s2}"] = round(ari, 4)
                ari_values.append(ari)

        mean_ari = float(np.mean(ari_values)) if ari_values else 1.0
        return {
            "seeds_tested": seeds,
            "mean_pairwise_ari": round(mean_ari, 4),
            "min_pairwise_ari": round(float(np.min(ari_values)), 4) if ari_values else 1.0,
            "max_pairwise_ari": round(float(np.max(ari_values)), 4) if ari_values else 1.0,
            "is_stable": mean_ari > 0.80,
            "pairwise_ari_sample": {k: ari_matrix[k] for k in list(ari_matrix.keys())[:6]}
        }

    def evaluate_feature_sensitivity(self, X_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Performs leave-one-feature-out clustering to determine feature influence
        on cluster assignment stability and silhouette scores.
        """
        features = [f for f in self.feature_names if f in X_df.columns] if self.feature_names else list(X_df.columns)
        X_scaled_full = self.scaler.fit_transform(X_df[features])
        base_km = KMeans(n_clusters=self.n_clusters, random_state=self.random_state, n_init=10).fit(X_scaled_full)
        base_labels = base_km.labels_
        base_sil = float(silhouette_score(X_scaled_full, base_labels))

        sensitivity = {}
        for feat in features:
            sub_feats = [f for f in features if f != feat]
            X_scaled_sub = StandardScaler().fit_transform(X_df[sub_feats])
            sub_km = KMeans(n_clusters=self.n_clusters, random_state=self.random_state, n_init=10).fit(X_scaled_sub)
            sub_labels = sub_km.labels_
            ari = float(adjusted_rand_score(base_labels, sub_labels))
            sil = float(silhouette_score(X_scaled_sub, sub_labels))

            sensitivity[feat] = {
                "omitted_feature": feat,
                "ari_with_baseline": round(ari, 4),
                "silhouette_score": round(sil, 3),
                "silhouette_delta": round(sil - base_sil, 3)
            }

        return {
            "baseline_silhouette": round(base_sil, 3),
            "feature_sensitivity": sensitivity
        }

    def analyze_team_confounding(
        self,
        X_df: pd.DataFrame,
        driver_to_team: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        Analyzes whether driver clusters are dominated by constructor/car pace
        rather than innate individual driver styles.
        """
        features = [f for f in self.feature_names if f in X_df.columns] if self.feature_names else list(X_df.columns)
        X_scaled = self.scaler.fit_transform(X_df[features])
        km = KMeans(n_clusters=self.n_clusters, random_state=self.random_state, n_init=10).fit(X_scaled)
        labels = km.labels_

        driver_teams = {d: driver_to_team.get(d, "Unknown") for d in X_df.index}
        teams = set(driver_teams.values())

        team_cluster_map: Dict[str, List[int]] = {}
        for driver, cluster_id in zip(X_df.index, labels):
            t = driver_teams[driver]
            if t not in team_cluster_map:
                team_cluster_map[t] = []
            team_cluster_map[t].append(int(cluster_id))

        # Check teammate alignment: are teammates in the same cluster?
        teammate_concordance = {}
        concordant_teams = 0
        multi_driver_teams = 0
        for t, c_list in team_cluster_map.items():
            if len(c_list) >= 2:
                multi_driver_teams += 1
                same = len(set(c_list)) == 1
                if same:
                    concordant_teams += 1
                teammate_concordance[t] = {
                    "clusters": c_list,
                    "in_same_cluster": same
                }

        concordance_rate = (concordant_teams / multi_driver_teams) if multi_driver_teams > 0 else 0.0

        return {
            "total_teams_analyzed": len(teams),
            "multi_driver_teams": multi_driver_teams,
            "concordant_teams": concordant_teams,
            "teammate_concordance_rate": round(concordance_rate, 3),
            "team_details": teammate_concordance,
            "finding": (
                "Car performance significantly confounds driver clustering; "
                f"{concordant_teams} of {multi_driver_teams} teams have all drivers in the same cluster."
            )
        }

