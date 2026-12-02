
import './App.css';

function App() {
  return (
    <div className="page">
      <div className="signup-container">

        <h1>Welcome to Supperly AI!</h1>
        <p className="subtitle">
          Create your account and personalize your nutrition journey.
        </p>

        <form className="signup-form">

          <h2>Account Information</h2>

          <label>Full Name</label>
          <input
            type="text"
            placeholder="Enter your full name"
            required
          />

          <label>Email Address</label>
          <input
            type="email"
            placeholder="Enter your email"
            required
          />

          <label>Password</label>
          <input
            type="password"
            placeholder="Create a password"
            required
          />

          <label>Confirm Password</label>
          <input
            type="password"
            placeholder="Confirm your password"
            required
          />

          <h2>Personal Profile</h2>

          <label>Age</label>
          <input
            type="number"
            placeholder="Enter your age"
            min="13"
            required
          />

          <label>Height (cm)</label>
          <input
            type="number"
            placeholder="Enter your height"
            min="1"
            required
          />

          <label>Weight (kg)</label>
          <input
            type="number"
            placeholder="Enter your weight"
            min="1"
            required
          />

          <label>Activity Level</label>
          <select required defaultValue="">
            <option value="" disabled>Select activity level</option>
            <option value="sedentary">Sedentary</option>
            <option value="light">Lightly Active</option>
            <option value="moderate">Moderately Active</option>
            <option value="active">Very Active</option>
          </select>

          <label>Fitness Goal</label>
          <select required defaultValue="">
            <option value="" disabled>Select your goal</option>
            <option value="lose">Weight Loss</option>
            <option value="maintain">Weight Maintenance</option>
            <option value="gain">Muscle Gain</option>
            <option value="healthy">General Health</option>
          </select>

          <button type="submit">Create Account</button>

        </form>

        <p className="login-link">
          Already have an account? <a href="#">Log in</a>
        </p>

      </div>
    </div>
  );
}

export default App;
