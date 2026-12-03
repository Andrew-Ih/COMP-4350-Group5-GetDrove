// Generated from contracts/openapi/routing.json by `npm run api:generate`. Do not edit.

export interface paths {
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/trips/{trip_id}/pickup-plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * A trip's pickup plan
         * @description Called by Trips for the trip day (#156): the accepted riders in order, with planned times from OSRM durations. Routing keeps it up to date from Trips' events and fixes it on `TripStarted` (#161). Trips shows null times if this fails.
         */
        get: operations["pickup_plan_internal_trips__trip_id__pickup_plan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/walk": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * The walking route to a pickup point
         * @description For drawing the walk from the rider to their pickup along streets and paths (#471), instead of a straight line. A POST so the rider's location is never in a URL; it isn't stored or logged. The frontend falls back to a straight line on an error.
         */
        post: operations["walk_walk_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/routes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compute and store a trip's driving route
         * @description Called by Trips when a trip is posted. Computes the driving route, stores it for matching, and returns its distance and duration. Target: under 3 seconds. Calling it again for the same trip replaces the route.
         */
        post: operations["compute_route_internal_routes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/matches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Find which trips pass near a rider
         * @description From the candidate trips, returns those whose route passes within walking distance of the rider along the road network (a rider across a river with no nearby crossing doesn't match), with the best pickup point for each. Trips that don't match are left out; an empty list is a normal result.
         */
        post: operations["match_trips_internal_matches_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/pickup-points": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pickup points for a rider on a trip
         * @description Called by Trips for the trip detail and when a seat is requested. Returns up to `limit` points on the trip's route, shortest walk first, each on a road a car can stop on and away from both ends of the route. Points in `exclude` (ones the rider rejected) are never returned.
         */
        post: operations["pickup_points_internal_pickup_points_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/detours": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Extra driving time for a new pickup
         * @description Called by Trips when a seat is requested. Puts the new pickup at the best place among the accepted ones (cheapest insertion) and returns the time it adds. Target: under 1 second; when the routing engine is slow it fails fast with 503 rather than returning a wrong number.
         */
        post: operations["detour_internal_detours_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/trips/{trip_id}/geometry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * A trip's route for the map
         * @description The route as a GeoJSON LineString. The trip's driver gets the full route. Anyone else gets it with the driver's end cut off, by the same margin pickup points keep from the ends (300 m in a straight line), so the driver's home is never shown. Routes stored before Sprint 2 have no driver or direction: both ends are cut off for everyone (#135).
         */
        get: operations["route_geometry_trips__trip_id__geometry_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/places": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Find a place by its address
         * @description For choosing your area by typing instead of tapping the map (#257): the rider home and Post a trip. Looks the address up with OpenStreetMap's geocoder (Nominatim, ADR 0027), only inside the area GetDrove covers, and returns up to 5 matches, best first. An empty list means nothing there matched. A POST, so what was typed is never in a URL; Routing doesn't write it to disk or logs. Searches are spaced at least 1 second apart for everyone together (Nominatim's usage policy), and repeated ones are answered from an in-memory cache for up to an hour.
         */
        post: operations["find_places_places_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** DetourRequest */
        DetourRequest: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /**
             * Acceptedpickups
             * @description Pickups of the riders already accepted, in pickup order.
             */
            acceptedPickups: components["schemas"]["Point"][];
            newPickup: components["schemas"]["Point"];
        };
        /** DetourResponse */
        DetourResponse: {
            /**
             * Addedseconds
             * @description Extra driving time for the new pickup, at its best place.
             * @example 180
             */
            addedSeconds: number;
            /**
             * Position
             * @description Where the new pickup goes in the pickup order (0 = first).
             * @example 1
             */
            position: number;
            /**
             * Totalseconds
             * @description Driving time of the whole trip with the new pickup.
             * @example 1500
             */
            totalSeconds: number;
        };
        /** HealthOut */
        HealthOut: {
            /**
             * Status
             * @constant
             */
            status: "ok";
            /** Service */
            service: string;
        };
        /** InvalidFieldOut */
        InvalidFieldOut: {
            /** Field */
            field: string;
            /** Message */
            message: string;
        };
        /** LineString */
        LineString: {
            /**
             * Type
             * @default LineString
             * @constant
             */
            type: "LineString";
            /**
             * Coordinates
             * @description [lng, lat] pairs (GeoJSON order).
             */
            coordinates: [
                number,
                number
            ][];
        };
        /** Match */
        Match: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /** @description Best point on the route for this rider: where they're picked up going to campus, or dropped off leaving it. Never near either end of the route, so the driver's own end stays private. */
            pickup: components["schemas"]["Pickup"];
            /**
             * Walkseconds
             * @description Walking time from the rider to the pickup.
             */
            walkSeconds: number;
            /**
             * Riderdistancemeters
             * @description Distance along the route from `pickup` to the trip's end. Going to campus, that's how far the rider rides; leaving campus, they ride the rest: the trip's distance minus this.
             */
            riderDistanceMeters: number;
        };
        /** MatchRequest */
        MatchRequest: {
            /** @description The rider's location. Used for matching only, never stored. */
            rider: components["schemas"]["Point"];
            /**
             * Tripids
             * @description Candidate trips Trips has already filtered by time, seats and status.
             */
            tripIds: string[];
        };
        /** MatchResponse */
        MatchResponse: {
            /**
             * Matches
             * @description Only trips whose route passes within walking distance.
             */
            matches: components["schemas"]["Match"][];
        };
        /** Pickup */
        Pickup: {
            /**
             * Label
             * @example Osborne St & River Ave
             */
            label: string;
            /** Lat */
            lat: number;
            /** Lng */
            lng: number;
        };
        /**
         * PickupPlan
         * @description The order and planned times for a trip's accepted riders (#160). Recomputed when a
         *     rider is accepted or leaves, fixed once the trip starts (#161).
         */
        PickupPlan: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /**
             * Stops
             * @description In order. Empty if no rider is accepted.
             */
            stops: components["schemas"]["PlannedStop"][];
            /**
             * Plannedarrivalat
             * Format: date-time
             * @description Campus going to campus; the last drop-off leaving it.
             */
            plannedArrivalAt: string;
            /**
             * Fixed
             * @description True once the trip has started.
             */
            fixed: boolean;
            /**
             * Computedat
             * Format: date-time
             */
            computedAt: string;
        };
        /** PickupPoint */
        PickupPoint: {
            /**
             * Id
             * @description Opaque ID of this point on the stored route. Trips sends it back when the rider requests a seat.
             * @example s42
             */
            id: string;
            /**
             * Label
             * @example Osborne St & River Ave
             */
            label: string;
            /** Lat */
            lat: number;
            /** Lng */
            lng: number;
            /**
             * Walkseconds
             * @description Walking time from the rider to this point.
             */
            walkSeconds: number;
            /**
             * Riderdistancemeters
             * @description Distance along the route from this point to the trip's end (as in `Match.riderDistanceMeters`).
             */
            riderDistanceMeters: number;
        };
        /** PickupPointsRequest */
        PickupPointsRequest: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /** @description The rider's location. Used for this answer only, never stored. */
            rider: components["schemas"]["Point"];
            /**
             * Limit
             * @description How many points to return at most.
             * @default 3
             */
            limit: number;
            /**
             * Exclude
             * @description IDs of points the rider rejected (#136). They're never returned, so the next best come back instead. At most 20.
             * @example [
             *       "s42",
             *       "s45"
             *     ]
             */
            exclude?: string[];
        };
        /** PickupPointsResponse */
        PickupPointsResponse: {
            /**
             * Pickups
             * @description Best (shortest walk) first. Never on an excluded road and never near either end of the route. Empty if the route doesn't pass within walking distance.
             */
            pickups: components["schemas"]["PickupPoint"][];
        };
        /** Place */
        Place: {
            /**
             * Label
             * @description A short name for the match, for the user to choose from: the street address or the place's name, then its neighbourhood.
             * @example 750 Osborne St, Fort Rouge
             */
            label: string;
            /**
             * Lat
             * @example 49.8664
             */
            lat: number;
            /**
             * Lng
             * @example -97.1386
             */
            lng: number;
        };
        /** PlaceSearchRequest */
        PlaceSearchRequest: {
            /**
             * Query
             * @description An address or place name as the user typed it, for example `750 Osborne St` or `Polo Park`. Used for this answer only: not written to disk or logs; repeated searches are cached in memory for up to an hour.
             * @example 750 Osborne St
             */
            query: string;
        };
        /** PlaceSearchResponse */
        PlaceSearchResponse: {
            /**
             * Places
             * @description Up to 5 matches inside the area GetDrove covers (the Winnipeg map), best first. Empty when nothing there matches: the user is told and can tap the map instead.
             */
            places: components["schemas"]["Place"][];
        };
        /** PlannedStop */
        PlannedStop: {
            /**
             * Requestid
             * Format: uuid
             */
            requestId: string;
            /**
             * Order
             * @description 1 = first.
             */
            order: number;
            /**
             * Plannedat
             * Format: date-time
             * @description Planned time at the rider's point: pickup going to campus, drop-off leaving it.
             */
            plannedAt: string;
        };
        /** Point */
        Point: {
            /**
             * Lat
             * @example 49.8794
             */
            lat: number;
            /**
             * Lng
             * @example -97.1663
             */
            lng: number;
        };
        /**
         * Problem
         * @description Every error response (RFC 9457 Problem Details, `application/problem+json`).
         */
        Problem: {
            /**
             * Type
             * @default about:blank
             */
            type: string;
            /** Title */
            title: string;
            /** Status */
            status: number;
            /** Detail */
            detail: string;
            /** Instance */
            instance: string;
            /**
             * Code
             * @description Stable error name.
             */
            code: string;
            /** Requestid */
            requestId?: string | null;
            /** Errors */
            errors?: components["schemas"]["InvalidFieldOut"][] | null;
        };
        /**
         * RouteFeature
         * @description A GeoJSON Feature (RFC 7946), ready for MapLibre.
         */
        RouteFeature: {
            /**
             * Type
             * @default Feature
             * @constant
             */
            type: "Feature";
            geometry: components["schemas"]["LineString"];
            properties: components["schemas"]["RouteProperties"];
        };
        /** RouteProperties */
        RouteProperties: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /** Distancemeters */
            distanceMeters: number;
            /** Durationseconds */
            durationSeconds: number;
        };
        /** RouteRequest */
        RouteRequest: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            origin: components["schemas"]["Point"];
            destination: components["schemas"]["Point"];
            /**
             * Driverid
             * @description The trip's driver, who sees the full route on the map. Sent from Sprint 2 (#135); null for routes stored before.
             */
            driverId?: string | null;
            /**
             * Direction
             * @description Which end is the driver's (the origin going to campus, the destination leaving it), so it can be hidden from riders. Null for routes stored before Sprint 2: both ends are then hidden from everyone.
             */
            direction?: ("to_campus" | "from_campus") | null;
        };
        /** RouteResponse */
        RouteResponse: {
            /**
             * Tripid
             * Format: uuid
             */
            tripId: string;
            /**
             * Distancemeters
             * @example 9800
             */
            distanceMeters: number;
            /**
             * Durationseconds
             * @example 1320
             */
            durationSeconds: number;
        };
        /** WalkRequest */
        WalkRequest: {
            /** @description Where the rider is. Used once, never stored or logged. */
            origin: components["schemas"]["Point"];
            /** @description The pickup point. */
            destination: components["schemas"]["Point"];
        };
        /** WalkResponse */
        WalkResponse: {
            geometry: components["schemas"]["LineString"];
            /** Distancemeters */
            distanceMeters: number;
            /** Durationseconds */
            durationSeconds: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthOut"];
                };
            };
        };
    };
    pickup_plan_internal_trips__trip_id__pickup_plan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PickupPlan"];
                };
            };
            /** @description No route or plan for this trip (code `trip_not_found`) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Not Found",
                     *       "status": 404,
                     *       "detail": "No route or plan for this trip",
                     *       "instance": "/internal/trips/{trip_id}/pickup-plan",
                     *       "code": "trip_not_found",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/trips/{trip_id}/pickup-plan",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The plan can't be worked out right now (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The plan can't be worked out right now",
                     *       "instance": "/internal/trips/{trip_id}/pickup-plan",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    walk_walk_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WalkRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WalkResponse"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/walk",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input, or the points are more than 3 km apart (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/walk",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The walking route can't be worked out right now (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The walking route can't be worked out right now",
                     *       "instance": "/walk",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    compute_route_internal_routes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RouteRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RouteResponse"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/routes",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The routing engine (OSRM) is unavailable or too slow (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The routing engine (OSRM) is unavailable or too slow",
                     *       "instance": "/internal/routes",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    match_trips_internal_matches_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MatchRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MatchResponse"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/matches",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The routing engine (OSRM) is unavailable or too slow (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The routing engine (OSRM) is unavailable or too slow",
                     *       "instance": "/internal/matches",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    pickup_points_internal_pickup_points_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PickupPointsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PickupPointsResponse"];
                };
            };
            /** @description No route stored for this trip (code `route_not_found`) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Not Found",
                     *       "status": 404,
                     *       "detail": "No route stored for this trip",
                     *       "instance": "/internal/pickup-points",
                     *       "code": "route_not_found",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/pickup-points",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The routing engine (OSRM) is unavailable or too slow (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The routing engine (OSRM) is unavailable or too slow",
                     *       "instance": "/internal/pickup-points",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    detour_internal_detours_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DetourRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DetourResponse"];
                };
            };
            /** @description No route stored for this trip (code `route_not_found`) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Not Found",
                     *       "status": 404,
                     *       "detail": "No route stored for this trip",
                     *       "instance": "/internal/detours",
                     *       "code": "route_not_found",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/internal/detours",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The routing engine (OSRM) is unavailable or too slow (code `routing_engine_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The routing engine (OSRM) is unavailable or too slow",
                     *       "instance": "/internal/detours",
                     *       "code": "routing_engine_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    route_geometry_trips__trip_id__geometry_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                trip_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RouteFeature"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/trips/{trip_id}/geometry",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description No route for this trip (code `route_not_found`) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Not Found",
                     *       "status": 404,
                     *       "detail": "No route for this trip",
                     *       "instance": "/trips/{trip_id}/geometry",
                     *       "code": "route_not_found",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/trips/{trip_id}/geometry",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    find_places_places_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlaceSearchRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlaceSearchResponse"];
                };
            };
            /** @description Missing or invalid access token (code `unauthorized`) */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unauthorized",
                     *       "status": 401,
                     *       "detail": "Missing or invalid access token",
                     *       "instance": "/places",
                     *       "code": "unauthorized",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Invalid input; `errors` lists the fields (code `invalid_input`) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Unprocessable Content",
                     *       "status": 422,
                     *       "detail": "Invalid input",
                     *       "instance": "/places",
                     *       "code": "invalid_input",
                     *       "requestId": "b1e2c3d4e5f6",
                     *       "errors": [
                     *         {
                     *           "field": "fieldName",
                     *           "message": "Field required"
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description The address lookup is unavailable, too slow or too busy; tap the map instead (code `geocoding_unavailable`) */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "type": "about:blank",
                     *       "title": "Service Unavailable",
                     *       "status": 503,
                     *       "detail": "The address lookup is unavailable, too slow or too busy; tap the map instead",
                     *       "instance": "/places",
                     *       "code": "geocoding_unavailable",
                     *       "requestId": "b1e2c3d4e5f6"
                     *     }
                     */
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
}
