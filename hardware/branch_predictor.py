
class BranchPredictor:

    STATE_NAMES = {
        0: "Strongly Not Taken",
        1: "Weakly Not Taken",
        2: "Weakly Taken",
        3: "Strongly Taken"
    }

    def __init__(self, initial_state=3):

        if initial_state not in (0, 1, 2, 3):
            raise ValueError(
                "Invalid branch predictor state"
            )

        self.initial_state = initial_state

        self.reset()

    def reset(self):

        self.counter = self.initial_state

        self.total_predictions = 0
        self.correct_predictions = 0
        self.incorrect_predictions = 0

    def predict(self):

        return self.counter >= 2

    def update(self, taken, prediction=None):

        if prediction is None:
            prediction = self.predict()

        self.total_predictions += 1

        if prediction == taken:
            self.correct_predictions += 1
        else:
            self.incorrect_predictions += 1

        if taken:
            self.counter = min(
                3,
                self.counter + 1
            )
        else:
            self.counter = max(
                0,
                self.counter - 1
            )

    @property
    def bits(self):

        return format(self.counter, "02b")

    @property
    def accuracy(self):

        if self.total_predictions == 0:
            return 0.0

        return (
            self.correct_predictions
            / self.total_predictions
        ) * 100

    def get_state(self):

        return {
            "counter": self.counter,
            "bits": self.bits,
            "state": self.STATE_NAMES[self.counter],
            "prediction": (
                "Taken"
                if self.predict()
                else "Not Taken"
            ),
            "total_predictions": self.total_predictions,
            "correct_predictions": self.correct_predictions,
            "incorrect_predictions": self.incorrect_predictions,
            "accuracy": self.accuracy
        }
