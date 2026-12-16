import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

# Load dataset
data = pd.read_csv("dataset/creditcard.csv")

# Display original dataset shape
print("Original Dataset Shape:", data.shape)

# Remove duplicate records
data = data.drop_duplicates()

# Display updated dataset shape
print("Dataset Shape After Removing Duplicates:", data.shape)

# Separate features and target
X = data.drop("Class", axis=1)
y = data["Class"]

print("\nFeatures Shape:", X.shape)
print("Target Shape:", y.shape)

# Display transaction distribution
print("\nTransaction Distribution:")
print(y.value_counts())

# Split dataset into training and testing data
X_train, X_test, y_train, y_test = train_test_split(
    X, y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

print("\nTraining Data Shape:", X_train.shape)
print("Testing Data Shape:", X_test.shape)

# Scale Time and Amount columns
scaler = StandardScaler()

X_train = X_train.copy()
X_test = X_test.copy()

X_train[["Time", "Amount"]] = scaler.fit_transform(
    X_train[["Time", "Amount"]]
)

X_test[["Time", "Amount"]] = scaler.transform(
    X_test[["Time", "Amount"]]
)

print("\nScaling Completed Successfully!")