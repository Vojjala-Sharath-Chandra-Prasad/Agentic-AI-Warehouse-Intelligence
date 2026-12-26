from faker.providers import BaseProvider


class IndianLocationProvider(BaseProvider):

    LOCATIONS = (
        ("Hyderabad", "Telangana", 17.3850, 78.4867),
        ("Warangal", "Telangana", 17.9689, 79.5941),

        ("Visakhapatnam", "Andhra Pradesh", 17.6868, 83.2185),
        ("Vijayawada", "Andhra Pradesh", 16.5062, 80.6480),
        ("Guntur", "Andhra Pradesh", 16.3067, 80.4365),
        ("Tirupati", "Andhra Pradesh", 13.6288, 79.4192),
        ("Kakinada", "Andhra Pradesh", 16.9891, 82.2475),
        ("Rajahmundry", "Andhra Pradesh", 17.0005, 81.8040),

        ("Chennai", "Tamil Nadu", 13.0827, 80.2707),
        ("Coimbatore", "Tamil Nadu", 11.0168, 76.9558),

        ("Bengaluru", "Karnataka", 12.9716, 77.5946),
        ("Mysuru", "Karnataka", 12.2958, 76.6394),

        ("Kochi", "Kerala", 9.9312, 76.2673),

        ("Mumbai", "Maharashtra", 19.0760, 72.8777),
        ("Pune", "Maharashtra", 18.5204, 73.8567),
        ("Nagpur", "Maharashtra", 21.1458, 79.0882),

        ("Ahmedabad", "Gujarat", 23.0225, 72.5714),
        ("Surat", "Gujarat", 21.1702, 72.8311),

        ("New Delhi", "Delhi", 28.6139, 77.2090),
        ("Gurugram", "Haryana", 28.4595, 77.0266),
        ("Noida", "Uttar Pradesh", 28.5355, 77.3910),

        ("Jaipur", "Rajasthan", 26.9124, 75.7873),
        ("Kolkata", "West Bengal", 22.5726, 88.3639),
        ("Bhubaneswar", "Odisha", 20.2961, 85.8245),
        ("Indore", "Madhya Pradesh", 22.7196, 75.8577),
        ("Guwahati", "Assam", 26.1445, 91.7362),
    )

    def indian_location(self):

        city, state, latitude, longitude = (
            self.random_element(self.LOCATIONS)
        )

        return {
            "city": city,
            "state": state,
            "country": "India",
            "latitude": latitude,
            "longitude": longitude,
        }