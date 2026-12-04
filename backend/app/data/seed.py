"""Demo seed data. Replace with MongoDB collections in Phase 2.
Jobs here are SAMPLES, not real vacancies."""

COURSES = [
    {"id": "c1", "title": "Alphabet & Numbers", "zone": "Kids Zone", "grade_range": "LKG-UKG", "language": "en", "offline_allowed": True},
    {"id": "c2", "title": "Science Basics", "zone": "School Zone", "grade_range": "6-8", "language": "en", "offline_allowed": True},
    {"id": "c3", "title": "MPC Exam Practice", "zone": "Intermediate", "grade_range": "11-12", "language": "en", "offline_allowed": False},
    {"id": "c4", "title": "Python for Beginners", "zone": "Graduation", "grade_range": "Degree+", "language": "en", "offline_allowed": True},
]

CAREER_PATHS = [
    {"id": "p1", "role": "Software Developer", "skills": ["Python", "JavaScript", "Git", "Problem solving"], "qualifications": ["B.Tech/BSc CS or self-taught + projects"], "reviewed_at": "2026-12-01"},
    {"id": "p2", "role": "Data Analyst", "skills": ["SQL", "Excel", "Statistics", "Visualization"], "qualifications": ["Any degree + analytics skills"], "reviewed_at": "2026-12-01"},
    {"id": "p3", "role": "Teacher / Educator", "skills": ["Subject knowledge", "Communication", "Lesson planning"], "qualifications": ["Degree + B.Ed (as per board rules)"], "reviewed_at": "2026-12-01"},
    {"id": "p4", "role": "Digital Marketer", "skills": ["SEO", "Content", "Analytics", "Social media"], "qualifications": ["Any degree + certification"], "reviewed_at": "2026-12-01"},
]

JOBS = [
    {"id": "j1", "title": "Junior Web Developer (SAMPLE)", "employer": "Demo Tech Pvt Ltd", "location": "Hyderabad", "work_mode": "hybrid", "type": "full-time", "eligibility": "Any degree", "source": "demo-feed", "source_url": "https://example.com/jobs/1", "last_checked": "2026-12-02", "deadline": "2026-12-31"},
    {"id": "j2", "title": "Data Analyst Intern (SAMPLE)", "employer": "Sample Analytics", "location": "Remote", "work_mode": "remote", "type": "internship", "eligibility": "Final-year / graduate", "source": "demo-feed", "source_url": "https://example.com/jobs/2", "last_checked": "2026-12-02", "deadline": None},
    {"id": "j3", "title": "Content Writer - Telugu (SAMPLE)", "employer": "Demo Media", "location": "Vijayawada", "work_mode": "on-site", "type": "part-time", "eligibility": "Any degree", "source": "demo-feed", "source_url": "https://example.com/jobs/3", "last_checked": "2026-12-02", "deadline": "2026-12-20"},
]
