CREATE TABLE `print_products` (
	`id` varchar(36) NOT NULL,
	`slug` varchar(180) NOT NULL,
	`title` varchar(220) NOT NULL,
	`category` varchar(120) NOT NULL,
	`price` int NOT NULL,
	`description` text NOT NULL,
	`formats` text NOT NULL,
	`fileKey` varchar(500) NOT NULL,
	`fileName` varchar(255) NOT NULL,
	`active` boolean NOT NULL DEFAULT true,
	`createdAt` timestamp NOT NULL DEFAULT (now()),
	`updatedAt` timestamp NOT NULL DEFAULT (now()) ON UPDATE CURRENT_TIMESTAMP,
	CONSTRAINT `print_products_id` PRIMARY KEY(`id`),
	CONSTRAINT `print_products_slug_unique` UNIQUE(`slug`)
);
