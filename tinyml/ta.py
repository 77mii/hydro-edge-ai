import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import (
    accuracy_score, f1_score, classification_report,
    confusion_matrix, ConfusionMatrixDisplay
)
from micromlgen import port

SEED = 42
DEPTHS = [2, 3, 4, 5, 6]

def train_and_export(csv_path, feature_cols, class_names, model_name, header_file):
    df = pd.read_csv(csv_path)
    label_to_id = {name: i for i, name in enumerate(class_names)}
    X = df[feature_cols].values.astype(np.float32)
    y = df["label"].map(label_to_id).values

    print(f"\n================ {model_name} ================")
    print("Total samples:", len(df))
    print("Class counts:\n", df["label"].value_counts().reindex(class_names))

    # 70/30 stratified split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.30, stratify=y, random_state=SEED
    )

    # Stratified 5-fold CV on 70% training split
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    best_depth, best_score = None, -1.0
    print("\n5-Fold CV Macro-F1 by max_depth:")
    for d in DEPTHS:
        clf = DecisionTreeClassifier(criterion="gini", max_depth=d, random_state=SEED)
        scores = cross_val_score(clf, X_train, y_train, cv=cv, scoring="f1_macro")
        mean_f1, std_f1 = scores.mean(), scores.std()
        print(f"  max_depth={d}: {mean_f1:.4f} +/- {std_f1:.4f}")
        # Strict > keeps the shallowest depth on ties
        if mean_f1 > best_score + 1e-9:
            best_score, best_depth = mean_f1, d

    # Fit final model on full 70% training split
    final_clf = DecisionTreeClassifier(
        criterion="gini", max_depth=best_depth, random_state=SEED
    )
    final_clf.fit(X_train, y_train)
    y_pred = final_clf.predict(X_test)

    print(f"\nSelected max_depth: {best_depth} | Nodes: {final_clf.tree_.node_count} "
          f"| Leaves: {final_clf.get_n_leaves()}")
    print(f"Test Accuracy:    {accuracy_score(y_test, y_pred):.4f}")
    print(f"Test Macro-F1:    {f1_score(y_test, y_pred, average='macro'):.4f}")
    print(f"Test Weighted-F1: {f1_score(y_test, y_pred, average='weighted'):.4f}")
    print("\nHeld-Out 30% Classification Report:")
    print(classification_report(y_test, y_pred, target_names=class_names, digits=4))

    # Confusion Matrix (300 DPI for Figure 6)
    cm = confusion_matrix(y_test, y_pred)
    print("Confusion Matrix:\n", cm)
    fig, ax = plt.subplots(figsize=(4.5, 3.8), dpi=300)
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=class_names)
    disp.plot(ax=ax, cmap="Blues", colorbar=False, values_format="d")
    ax.set_title(f"{model_name} (Depth={best_depth})")
    plt.xticks(rotation=25, ha="right")
    plt.tight_layout()
    plt.savefig(f"{model_name.lower()}_cm.png", dpi=300)
    plt.close()

    # Export C++ header via micromlgen
    c_code = port(final_clf, classname=model_name)
    with open(header_file, "w") as f:
        f.write(c_code)
    print(f"Exported C++ header: {header_file} ({len(c_code.encode('utf-8'))} source bytes)")

    return X_test, y_pred

# Run both models
X_clim_test, y_clim_pred = train_and_export(
    "climate_dataset.csv",
    ["delta_air_temp", "delta_rh"],
    ["idle", "fan_needed", "mist_needed"],
    "ClimateTree",
    "climate_model.h"
)

X_nutr_test, y_nutr_pred = train_and_export(
    "nutrient_dataset.csv",
    ["delta_water_temp", "delta_tds", "delta_ph"],
    ["idle", "dose_ab_mix", "dose_ph_down", "dose_fresh_water"],
    "NutrientTree",
    "nutrient_model.h"
)

# Generate C++ header with all held-out test vectors for ESP32 parity + latency check
with open("parity_test_vectors.h", "w") as f:
    def dump_arrays(prefix, X_arr, y_arr):
        n, d = X_arr.shape
        f.write(f"const int {prefix}_N = {n};\n")
        f.write(f"float {prefix}_X[{n}][{d}] = {{\n")
        for row in X_arr:
            f.write("  {" + ", ".join(f"{v:.4f}f" for v in row) + "},\n")
        f.write("};\n")
        f.write(f"const int {prefix}_Y[{n}] = {{" + ", ".join(map(str, y_arr)) + "};\n\n")
    dump_arrays("CLIM", X_clim_test, y_clim_pred)
    dump_arrays("NUTR", X_nutr_test, y_nutr_pred)

print("\nGenerated parity_test_vectors.h for ESP32 verification.")