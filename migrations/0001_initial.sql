-- Initial schema, from the SQLAlchemy models in src/lib/models.py.

CREATE TABLE events (
  title VARCHAR NOT NULL,
  description VARCHAR,
  location VARCHAR NOT NULL,
  date VARCHAR NOT NULL,
  image_url VARCHAR,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE products (
  name VARCHAR NOT NULL,
  description VARCHAR,
  points INTEGER NOT NULL,
  stock INTEGER NOT NULL,
  image_url VARCHAR,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE tasks (
  name VARCHAR NOT NULL,
  description VARCHAR NOT NULL,
  points INTEGER NOT NULL,
  criteria VARCHAR NOT NULL,
  image_url VARCHAR,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id)
);

CREATE TABLE users (
  email VARCHAR NOT NULL,
  password VARCHAR NOT NULL,
  name VARCHAR NOT NULL,
  points INTEGER NOT NULL,
  bio VARCHAR,
  birthday VARCHAR,
  security VARCHAR,
  role VARCHAR(5) NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (email)
);

CREATE TABLE event_attendees (
  event_id VARCHAR NOT NULL,
  user_id VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(event_id) REFERENCES events (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE messages (
  sender_id VARCHAR NOT NULL,
  receiver_id VARCHAR NOT NULL,
  message VARCHAR NOT NULL,
  is_visible BOOLEAN NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(sender_id) REFERENCES users (id),
  FOREIGN KEY(receiver_id) REFERENCES users (id)
);

CREATE TABLE posts (
  user_id VARCHAR NOT NULL,
  content VARCHAR NOT NULL,
  image_url VARCHAR,
  shares INTEGER NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE rooms (
  user_1 VARCHAR NOT NULL,
  user_2 VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_1) REFERENCES users (id),
  FOREIGN KEY(user_2) REFERENCES users (id)
);

CREATE TABLE task_status (
  task_id VARCHAR NOT NULL,
  user_id VARCHAR NOT NULL,
  completed BOOLEAN NOT NULL,
  attempts INTEGER NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(task_id) REFERENCES tasks (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE transactions (
  user_id VARCHAR NOT NULL,
  type VARCHAR(10) NOT NULL,
  amount INTEGER NOT NULL,
  description VARCHAR,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE user_follows (
  user_id VARCHAR NOT NULL,
  follower_id VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(follower_id) REFERENCES users (id)
);

CREATE TABLE post_comments (
  message VARCHAR NOT NULL,
  post_id VARCHAR NOT NULL,
  user_id VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(post_id) REFERENCES posts (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE post_likes (
  post_id VARCHAR NOT NULL,
  user_id VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(post_id) REFERENCES posts (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE post_save (
  post_id VARCHAR NOT NULL,
  user_id VARCHAR NOT NULL,
  id VARCHAR NOT NULL,
  created_at VARCHAR NOT NULL,
  updated_at VARCHAR NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(post_id) REFERENCES posts (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
